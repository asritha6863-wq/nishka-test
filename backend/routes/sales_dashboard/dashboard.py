# ruff: noqa: F403, F405
"""Dashboard (performance, my-dashboard, visibility, v2) endpoints — extracted verbatim from the former
routes/sales_dashboard.py (package split, v213.117). Logic unchanged;
shared names (router, constants, helpers, imports) come from `.core`."""
from helpers.resp_cache import cached  # pt.571
from .core import *  # noqa: F401,F403
from .core import _build_gold_making_discount, _build_studded_discount, _is_sales_target_eligible  # noqa: F401
from helpers.incentive_exempt import incentive_gp_expr  # noqa: E402
from helpers.gold_gp_tiers import tier_for as _gp_tier_for  # noqa: E402

# --- /v2/targets (Target vs Actual) TTL cache -----------------------------
# The YTD (month=0) roll-up for a broad scope is a heavy CPU-bound aggregation
# that could cold-start >60s and 502 at the ingress under concurrent load.
# A short in-memory cache keyed on the exact request params serves repeat /
# concurrent loads instantly. TTL-only (no write-invalidation) — a freshly set
# target reflects within _TVA_TTL seconds, acceptable for this read view.
import time as _tva_time  # noqa: E402
_TVA_CACHE: Dict[str, tuple] = {}
_TVA_TTL = 120.0

# --- /v2/dashboard TTL cache -----------------------------------------------
# The v2 dashboard fans out ~16 concurrent aggregations (see get_dashboard_v2).
# A short per-params in-memory cache serves repeat / concurrent loads instantly
# so a cold ~11s load isn't paid on every navigation and concurrent cold loads
# don't stack up at the ingress. TTL-only — a fresh upload reflects within
# _V2_TTL seconds (acceptable for this read view).
_V2_CACHE: Dict[str, tuple] = {}
_V2_TTL = 90.0
# pt.251 — entries filled by the keep-warm pre-warmer live longer (until the
# next ping) so leadership's first open is instant; uploads/reassignments call
# invalidate_dashboard_cache() so a warm entry can never serve stale data.
_V2_WARM_KEYS: set = set()
_V2_WARM_TTL = 660.0


def v2_cache_key(employee_id, period, year, month, from_date, to_date, branch=None, article_type=None, purity=None) -> str:
    return repr((employee_id, period, year, month, from_date, to_date, branch, article_type, purity))


def invalidate_dashboard_cache() -> int:
    n = len(_V2_CACHE)
    _V2_CACHE.clear()
    _V2_WARM_KEYS.clear()
    _KT_CACHE.clear()
    return n


def clear_targets_vs_actuals_cache():
    """Invalidate the Target-vs-Actual cache (call after bulk target writes if
    an immediate refresh is ever required)."""
    _TVA_CACHE.clear()


_SILVER_LABELS = {"SJW": "Silver Jewellery", "SCSB": "Silver Coins & Bars"}


def _build_silver_split(rows: list) -> dict:
    """pt.272 — Silver Split View: fold the silver_split facet into by_article + by_purity lists."""
    by_article: Dict[str, dict] = {}
    by_purity: Dict[str, dict] = {}
    for r in rows or []:
        key = r.get("_id") or {}
        art = (key.get("article") or "").upper()
        pur = str(key.get("purity") or "").strip().upper() or "UNSPECIFIED"
        bills = set(r.get("invoices") or [])
        for bucket, k in ((by_article, art), (by_purity, pur)):
            e = bucket.setdefault(k, {"net_amount": 0.0, "gross_wt": 0.0, "profit": 0.0, "pcs": 0, "_inv": set()})
            e["net_amount"] += r.get("net_amount", 0) or 0
            e["gross_wt"] += r.get("gross_wt", 0) or 0
            e["profit"] += r.get("profit", 0) or 0
            e["pcs"] += r.get("pcs", 0) or 0
            e["_inv"] |= bills

    def _finish(bucket, label_fn):
        out = []
        for k, e in bucket.items():
            net = e["net_amount"]
            out.append({
                "key": k,
                "label": label_fn(k),
                "net_amount": round(net, 2),
                "gross_wt": round(e["gross_wt"], 3),
                "profit": round(e["profit"], 2),
                "gp_pct": round(e["profit"] / net * 100, 2) if net > 0 else 0,
                "pcs": int(e["pcs"]),
                "bills": len(e["_inv"]),
            })
        out.sort(key=lambda x: -x["net_amount"])
        return out

    return {
        "by_article": _finish(by_article, lambda k: _SILVER_LABELS.get(k, k)),
        "by_purity": _finish(by_purity, lambda k: k),
    }



@router.get("/performance")
@cached("sales", 300)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def get_performance_dashboard(
    month: int = Query(...),
    year: int = Query(...),
    branch: Optional[str] = Query(None),
    employee_name: Optional[str] = Query(None),
    employee_id: Optional[str] = Query(None, description="For role-based branch scoping"),
):
    """
    Get sales performance data with target achievement and incentive calculation.
    Returns per-salesperson data with targets, actuals, achievement %, and incentives.

    When `employee_id` is supplied, results are scoped to the user's allowed
    branches (directors → assigned_branches; admins → all).
    """
    # Build date range for the month
    from_date = f"{year}-{month:02d}-01"
    if month == 12:
        to_date = f"{year + 1}-01-01"
    else:
        to_date = f"{year}-{month + 1:02d}-01"
    # Use day before next month start
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    to_date = f"{year}-{month:02d}-{last_day}"

    # Get actual sales from sales_invoices (includes returns — negative amounts net out)
    match_filter = {
        "date": {"$gte": from_date, "$lte": to_date}
    }
    if branch:
        match_filter["branch"] = branch.upper()
    if employee_name:
        match_filter["sales_person"] = employee_name.upper()

    # v213.160 — Build the salesperson roster via the SHARED helper so the
    # Set-Targets dashboard and the Performance Review screen are GUARANTEED
    # identical. The helper aggregates sales (sales_amount/GP), unions in every
    # active sales-eligible employee (even with ZERO sales so targets can be
    # pre-set), resolves the branch from the HR posting (users.branch_id) so
    # Employee-Management moves reflect immediately, and applies directee/branch
    # scoping. `match_filter` above is still used for the latest-date lookup.
    sp_map, blocked_names = await aggregate_salespeople_performance(
        year, month, employee_id, branch=branch, employee_name=employee_name,
    )

    # Get targets — read BOTH sales (target_amount) AND GP (gp_target_amount)
    # so the dashboard reflects whichever metric directors uploaded. The new
    # /excel/upload-targets flow (v200) only sets gp_target_amount; previously
    # this endpoint ignored it entirely and showed "Not set" for every row.
    # Normalize the employee_name key to UPPERCASE to match sales_invoices.sales_person.
    #
    # v213.234 (2026-06-22) — Do NOT filter targets by `branch`. A salesperson's
    # monthly target belongs to the PERSON and must follow them across branch
    # transfers. The roster (sp_map) is already branch-scoped by the shared
    # helper, and targets are matched by NAME below. Filtering the target query
    # by branch made transferred staff (whose target row still carries their OLD
    # branch — e.g. Safari Mall openers with June rows under KARAMA/HAMDAN/MUSAFFAH)
    # show "Not set" in the branch-filtered portal Salesperson-Performance view,
    # even though the un-filtered view + the mobile app resolve them correctly.
    target_query = {"month": month, "year": year}

    # v213.246 — attach targets by CANONICAL employee name (shared resolver +
    # most-recent dedup) so a target saved under a POS spelling (e.g.
    # 'NITHYALAKSHMI M') is no longer shown as "Not set". Keeps Set-Targets in
    # lockstep with Performance Review / Payout Sheet / Incentive Audit.
    from helpers.salesperson_match import build_target_maps
    _perf_target_rows = await db[EMP_TARGETS_COL].find(target_query, {"_id": 0}).to_list(None)
    emp_targets, emp_gp_targets, _ = await build_target_maps(db, _perf_target_rows)

    branch_targets = {}
    btq = {"month": month, "year": year}
    if branch:
        btq["branch"] = branch.upper()
    async for t in db[TARGETS_COL].find(btq, {"_id": 0}):
        branch_targets[t["branch"]] = t.get("target_amount", 0)

    # Fallback: if no legacy `branch_sales_targets` entries, pull from
    # `branch_monthly_targets` populated by the Nishka "Target Branch Wise" Excel
    # upload (/api/excel/upload-nishka-targets). Sums all categories × products
    # for metric=sales so the dashboard agrees with the Nishka heatmap.
    if not branch_targets:
        mtq = {"year": year, "month": month, "metric": "sales"}
        if branch:
            mtq["branch"] = branch.lower()
        async for t in db["branch_monthly_targets"].find(mtq, {"_id": 0}):
            br = (t.get("branch") or "").upper()
            if not br:
                continue
            branch_targets[br] = branch_targets.get(br, 0) + float(t.get("amount") or 0)

    # Get incentive slabs PLUS top-level policy fields (min_eligibility_pct,
    # common_pool_pct, gold_gp_rate etc.). Passing the FULL setting dict —
    # not just the bare slab list — is critical: calc_incentive's eligibility
    # floor (08/05/2026 policy: <30% GP → AED 0) only fires when the full
    # setting is supplied. Bug fix v206 (15/05/2026): previously this endpoint
    # passed `slabs` (list) which silently bypassed the floor and produced
    # AED 64.63 incentives for salespeople at 6% achievement — mobile
    # /v2/dashboard correctly returned AED 0 for the same person, hence the
    # user's complaint "incentive amount different across app and backend".
    setting = await get_incentive_setting()
    slabs = setting.get("target_slabs") or DEFAULT_TARGET_SLABS

    # blocked_names (HO / Director / non-sales / deactivated) is returned by the
    # shared helper above and those names are already excluded from sp_map.

    # Calculate performance for each salesperson
    # Match-key is UPPERCASE (sales_invoices.sales_person is always upper).
    # When ONLY gp_target_amount is uploaded (the new format flow), we fall
    # back to GP-vs-GP comparison so the dashboard doesn't show "Not set".
    results = []
    for sp_name, s in sp_map.items():
        match_key = (sp_name or "").strip().upper()
        if match_key in blocked_names:
            continue  # not a target-eligible salesperson (HO / Director / non-sales)
        sales_target = emp_targets.get(match_key, 0)
        gp_target = emp_gp_targets.get(match_key, 0)
        if sales_target > 0:
            target = sales_target
            achievement_pct = (s["total_sales"] / target * 100)
            target_metric = "sales"
        elif gp_target > 0:
            target = gp_target
            achievement_pct = (s["total_profit"] / target * 100) if target > 0 else 0
            target_metric = "gp"
        else:
            target = 0
            achievement_pct = 0
            target_metric = "none"

        # Pass the FULL setting dict (not just `slabs`) so calc_incentive's
        # min_eligibility_pct floor fires correctly. v206 fix — was passing
        # `slabs` list, which made setting={} inside calc_incentive and
        # silently bypassed the 30% eligibility floor.
        incentive = calc_incentive(achievement_pct, s, setting)

        results.append({
            "sales_person": sp_name,
            "branch": s["branch"],
            "hr_branch": s.get("hr_branch", ""),
            "branch_mismatch": s.get("branch_mismatch", False),
            "total_sales": round(s["total_sales"], 2),
            "total_net": round(s["total_net"], 2),
            "total_profit": round(s["total_profit"], 2),
            "true_gp": round(s.get("true_profit", s["total_profit"]), 2),
            "promo_adjustment": round(s.get("promo_adjustment", 0), 2),
            "total_gross_wt": round(s["total_gross_wt"], 3),
            "total_bills": s["total_bills"],
            "target_amount": target,
            "sales_target_amount": sales_target,
            "target_metric": target_metric,
            "achievement_pct": round(achievement_pct, 1),
            "gp_achievement_pct": round((s["total_profit"] / gp_target * 100) if gp_target > 0 else 0, 1),
            "gp_target_amount": round(gp_target, 2),
            "total_pieces": s.get("total_pieces", 0),
            "incentive": incentive,
            "categories": s["categories"],
            "roster_warning": s.get("roster_warning"),
        })

    # Rank by GP-target ACHIEVEMENT % descending (highest achiever first), per the
    # 27/06/2026 policy — staff are recognised by how well they hit their GP target,
    # not by raw GP/turnover. Ties broken by GP then sales. Salespeople with no GP
    # target (achievement 0) naturally fall to the bottom.
    results.sort(key=lambda x: (x.get("gp_achievement_pct", 0), x.get("total_profit", 0), x.get("total_sales", 0)), reverse=True)

    # Add rank
    for i, r in enumerate(results):
        r["rank"] = i + 1

    # Branch summary
    branch_summary = {}
    for r in results:
        br = r["branch"]
        if br not in branch_summary:
            branch_summary[br] = {
                "branch": br,
                "total_sales": 0, "total_profit": 0, "total_bills": 0,
                "total_gross_wt": 0, "salespeople_count": 0,
                "target_amount": branch_targets.get(br, 0),
                "gp_target_amount": 0,
                "total_incentive": 0
            }
        bs = branch_summary[br]
        bs["total_sales"] += r["total_sales"]
        bs["total_profit"] += r["total_profit"]
        bs["total_bills"] += r["total_bills"]
        bs["total_gross_wt"] += r["total_gross_wt"]
        bs["salespeople_count"] += 1
        bs["gp_target_amount"] += r.get("gp_target_amount", 0) or 0
        bs["total_incentive"] += r["incentive"]["total_incentive"]

    for br, bs in branch_summary.items():
        bs["total_sales"] = round(bs["total_sales"], 2)
        bs["total_profit"] = round(bs["total_profit"], 2)
        bs["total_gross_wt"] = round(bs["total_gross_wt"], 3)
        bs["total_incentive"] = round(bs["total_incentive"], 2)
        bs["gp_target_amount"] = round(bs["gp_target_amount"], 2)
        bs["gp_target_source"] = "staff"
        # Sales-based achievement (kept for reference/back-compat)
        bs["achievement_pct"] = round((bs["total_sales"] / bs["target_amount"] * 100) if bs["target_amount"] > 0 else 0, 1)
        # GP-based achievement = branch GP ÷ sum of the branch's salespeople GP-targets.
        # This is what the dashboard now headlines so branch cards match the
        # (GP-based) salesperson rows beneath them.
        bs["gp_achievement_pct"] = round((bs["total_profit"] / bs["gp_target_amount"] * 100) if bs["gp_target_amount"] > 0 else 0, 1)

    # pt.486 — a store whose staff GP targets are not entered yet (BARSHA Nov-2026: only scheme targets were saved;
    # AL QUOZ: none) used to read "GP Target: AED 0.00 · 0 %". Fall back to the store's own monthly GP target from the
    # Target sheet and SAY so, so the card is honest and the director knows the staff targets are still missing.
    _no_staff_gp = [br for br, bs in branch_summary.items() if bs["gp_target_amount"] <= 0]
    if _no_staff_gp:
        _store_gp: Dict[str, float] = {}
        async for t in db["branch_monthly_targets"].find({"year": year, "month": month, "metric": "gp", "category": {"$ne": "__rollup__"}}, {"_id": 0, "branch": 1, "amount": 1}):
            k = normalize_branch(t.get("branch") or "")
            _store_gp[k] = _store_gp.get(k, 0.0) + float(t.get("amount") or 0)
        for br in _no_staff_gp:
            bs = branch_summary[br]
            sheet_gp = round(_store_gp.get(normalize_branch(br), 0.0), 2)
            bs["staff_gp_target_amount"] = 0.0
            if sheet_gp > 0:
                bs["gp_target_amount"] = sheet_gp
                bs["gp_target_source"] = "store_sheet"
                bs["gp_target_note"] = f"Store target from the Target sheet — staff GP targets for {calendar.month_abbr[month]} {year} are not entered yet"
                bs["gp_achievement_pct"] = round(bs["total_profit"] / sheet_gp * 100, 1)
            else:
                bs["gp_target_source"] = "none"
                bs["gp_target_note"] = f"No GP target for {calendar.month_abbr[month]} {year} — neither staff targets nor a Target-sheet upload"

    return {
        "month": month,
        "year": year,
        "branch_filter": branch,
        "salespeople": results,
        # pt.279 — people on this roster ONLY because of the HR "Always include" override
        "roster_warnings": [{"sales_person": r["sales_person"], "branch": r["branch"], **r["roster_warning"]} for r in results if r.get("roster_warning")],
        "branch_summary": list(branch_summary.values()),
        "slabs_used": slabs,
        # Actual latest invoice date for the queried window (not the end-of-month).
        # Prevents the dashboard from claiming "data till 30/04/2026" when the
        # most recent invoice is actually dated 22/04.
        "last_data_date": (
            (await db[SALES_COL].find_one(match_filter, {"_id": 0, "date": 1}, sort=[("date", -1)]) or {}).get("date")
            or to_date
        ),
    }


# ============ ROLE-BASED DASHBOARD FOR MOBILE ============

# Roles that see all data


@router.get("/my-dashboard")
async def get_my_dashboard(
    employee_id: str = Query(...),
    month: int = Query(...),
    year: int = Query(...)
):
    """
    Role-based sales dashboard.
    - Management: all branches
    - Directors/Zonal/Cluster: their assigned_branches
    - Employees: own sales + ranking in their branch
    - HO employees: returns empty (no sales dashboard)
    """
    import calendar

    # Lookup user
    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "assigned_branches": 1, "can_view_all_branches": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = (user.get("role") or "employee").lower()
    user_name = (user.get("name") or "").upper()
    branch_id = (user.get("branch_id") or "").upper()
    assigned_branches = user.get("assigned_branches") or []

    # HO employees (non-management, non-director) get no sales dashboard
    if role not in MANAGEMENT_ROLES and role not in DIRECTOR_ROLES and role != "manager" and not assigned_branches and not user.get("can_view_all_branches"):
        if branch_id == HO_BRANCH or branch_id == "HO":
            return {
                "access": "none",
                "reason": "HO employees do not have a sales dashboard",
                "month": month, "year": year
            }

    # Build date range
    last_day = calendar.monthrange(year, month)[1]
    from_date = f"{year}-{month:02d}-01"
    to_date = f"{year}-{month:02d}-{last_day}"

    # Determine which branches to query
    branch_filter = None
    if role in MANAGEMENT_ROLES:
        branch_filter = None  # all branches
    elif role in DIRECTOR_ROLES:
        # v213.143 — director scope = directed branches (director_id) ∪ assigned_branches.
        from helpers.branch_scope import get_director_branch_codes
        _directed = await get_director_branch_codes(db, employee_id)
        _combined = list(dict.fromkeys([b.upper() for b in assigned_branches] + _directed))
        if _combined:
            branch_filter = _combined
        elif branch_id:
            branch_filter = [branch_id]
        else:
            branch_filter = None
    else:
        # pt.403 — managers / employees: explicit assignments (Permission Center) widen the stationed branch
        branch_filter, _ = granted_scope(role, branch_id, assigned_branches, bool(user.get("can_view_all_branches")))

    # Resolve branch name mismatches (e.g. "AL KARAMA" vs "KARAMA", "Mussafah" vs "MUSAFFAH")
    if branch_filter is not None:
        sales_branches = await db[SALES_COL].distinct("branch")
        sales_set = {b.upper() for b in sales_branches if b}
        expanded = set(branch_filter)
        def _norm(s):
            s = s.upper().replace("AL ", "").replace("AL-", "").strip()
            out = []
            for c in s:
                if not out or c != out[-1]:
                    out.append(c)
            return "".join(out)
        for ab in list(branch_filter):
            ab_upper = ab.upper()
            ab_norm = _norm(ab)
            for sb in sales_set:
                sb_norm = _norm(sb)
                if sb in ab_upper or ab_upper in sb or ab_norm == sb_norm:
                    expanded.add(sb)
                elif ab_norm in sb_norm or sb_norm in ab_norm:
                    expanded.add(sb)
        branch_filter = list(expanded)

    # Build match filter
    match_filter = {
        "date": {"$gte": from_date, "$lte": to_date}
    }
    if branch_filter:
        if len(branch_filter) == 1:
            match_filter["branch"] = branch_filter[0]
        else:
            match_filter["branch"] = {"$in": branch_filter}

    # Aggregate sales by salesperson — per-person GP = shared incentive GP
    _inc_gp = await incentive_gp_expr(from_date, to_date)
    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"sp": "$sales_person", "branch": "$branch", "cat": "$article_type"},
            "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
            "gross_wt": {"$sum": "$gross_wt"},
            "net_wt": {"$sum": "$net_wt"},
            "sales_amount": {"$sum": "$sales_amount"},
            "net_amount": {"$sum": "$net_amount"},
            "collected_making": {"$sum": "$collected_making"},
            "profit": {"$sum": _inc_gp}
        }}
    ]
    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)

    # Build per-salesperson data
    sp_map = {}
    for r in rows:
        sp = r["_id"]["sp"]
        br = normalize_branch(r["_id"]["branch"])
        cat = r["_id"]["cat"]
        bills = len(r["invoices"])
        if sp not in sp_map:
            sp_map[sp] = {
                "sales_person": sp, "branch": br,
                "total_sales": 0, "total_net": 0, "total_profit": 0,
                "total_gross_wt": 0, "total_bills": 0,
                "gold_gjw_wt": 0, "diamond_making": 0,
                "precious_making": 0, "uncut_making": 0,
                "categories": {}
            }
        s = sp_map[sp]
        s["total_sales"] += r["sales_amount"]
        s["total_net"] += r["net_amount"]
        s["total_profit"] += r["profit"]
        s["total_gross_wt"] += r["gross_wt"]
        s["total_bills"] += bills
        s["categories"][cat] = {
            "bills": bills, "gross_wt": round(r["gross_wt"], 3),
            "sales_amount": round(r["sales_amount"], 2),
            "collected_making": round(r["collected_making"], 2),
            "profit": round(r["profit"], 2)
        }
        if cat in ("GJW", "GCGB"):
            s["gold_gjw_wt"] += r["gross_wt"]
        elif cat == "DJW":
            s["diamond_making"] += r["collected_making"]
        elif cat == "PRJW":
            s["precious_making"] += r["collected_making"]
        elif cat == "UDJW":
            s["uncut_making"] += r["collected_making"]

    # Get targets
    emp_targets = {}
    async for t in db[EMP_TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}):
        emp_targets[t["employee_name"]] = t.get("target_amount", 0)
    branch_targets = {}
    async for t in db[TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}):
        branch_targets[t["branch"]] = t.get("target_amount", 0)

    slabs = await get_incentive_slabs()

    results = []
    for sp_name, s in sp_map.items():
        target = emp_targets.get(sp_name, 0)
        achievement_pct = (s["total_sales"] / target * 100) if target > 0 else 0
        incentive = calc_incentive(achievement_pct, s, slabs)
        results.append({
            "sales_person": sp_name, "branch": s["branch"],
            "total_sales": round(s["total_sales"], 2),
            "total_net": round(s["total_net"], 2),
            "total_profit": round(s["total_profit"], 2),
            "total_gross_wt": round(s["total_gross_wt"], 3),
            "total_bills": s["total_bills"],
            "target_amount": target,
            "achievement_pct": round(achievement_pct, 1),
            "incentive": incentive, "categories": s["categories"]
        })
    # Rank by GP (total_profit) descending — profitability over volume.
    # Ties broken by sales so the order is deterministic.
    results.sort(key=lambda x: (x.get("total_profit", 0), x.get("total_sales", 0)), reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i + 1

    # Branch summary
    branch_summary = {}
    for r in results:
        br = r["branch"]
        if br not in branch_summary:
            branch_summary[br] = {
                "branch": br, "total_sales": 0, "total_profit": 0,
                "total_bills": 0, "total_gross_wt": 0, "salespeople_count": 0,
                "target_amount": branch_targets.get(br, 0), "total_incentive": 0,
                "salespeople": []
            }
        bs = branch_summary[br]
        bs["total_sales"] += r["total_sales"]
        bs["total_profit"] += r["total_profit"]
        bs["total_bills"] += r["total_bills"]
        bs["total_gross_wt"] += r["total_gross_wt"]
        bs["salespeople_count"] += 1
        bs["total_incentive"] += r["incentive"]["total_incentive"]
        bs["salespeople"].append(r)
    for br, bs in branch_summary.items():
        bs["total_sales"] = round(bs["total_sales"], 2)
        bs["total_profit"] = round(bs["total_profit"], 2)
        bs["total_gross_wt"] = round(bs["total_gross_wt"], 3)
        bs["total_incentive"] = round(bs["total_incentive"], 2)
        bs["achievement_pct"] = round((bs["total_sales"] / bs["target_amount"] * 100) if bs["target_amount"] > 0 else 0, 1)

    # Find user's own data
    my_data = None
    my_rank = None
    for r in results:
        if r["sales_person"] == user_name or user_name in r["sales_person"] or r["sales_person"] in user_name:
            my_data = r
            my_rank = r["rank"]
            break

    # Get last data date
    last_date_doc = await db[SALES_COL].find_one(
        {"date": {"$ne": None}},
        {"_id": 0, "date": 1},
        sort=[("date", -1)]
    )
    last_data_date = last_date_doc["date"] if last_date_doc else None

    # Determine access level
    if role in MANAGEMENT_ROLES:
        access = "full"
    elif role in DIRECTOR_ROLES:
        access = "director"
    else:
        # pt.403 — explicit branch assignments / view-all give a non-director the multi-store ("director") view
        _, access = granted_scope(role, branch_id, assigned_branches, bool(user.get("can_view_all_branches")))

    return {
        "access": access,
        "role": role,
        "user_name": user_name,
        "assigned_branches": assigned_branches,
        "month": month,
        "year": year,
        "last_data_date": last_data_date,
        "my_data": my_data,
        "my_rank": my_rank,
        "total_salespeople": len(results),
        "salespeople": results if access != "employee" else [],
        "branch_summary": sorted(branch_summary.values(), key=lambda x: x["total_sales"], reverse=True),
        "slabs_used": slabs
    }


# ============ VISIBILITY SETTINGS ============



@router.get("/visibility")
async def get_visibility_settings():
    """Get sales dashboard visibility settings per role."""
    doc = await db[VISIBILITY_COL].find_one({}, {"_id": 0})
    if doc and doc.get("roles"):
        return {"roles": doc["roles"]}
    return {"roles": DEFAULT_VISIBILITY}


@router.put("/visibility")
async def update_visibility_settings(roles: Dict[str, Dict[str, bool]]):
    """Update sales dashboard visibility settings per role."""
    await db[VISIBILITY_COL].update_one(
        {},
        {"$set": {"roles": roles, "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True
    )
    return {"success": True, "roles": roles}


# ============ ENHANCED DASHBOARD V2 (Revamped) ============



def granted_scope(role: str, branch_id: str, assigned_branches: list, can_view_all: bool = False):
    """pt.403 — Permission Center → Employee Branch Assignments is an explicit grant for ANY non-director role
    (managers / employees used to be pinned to their stationed branch no matter what was assigned, so "Save
    Assignments" looked broken). Returns (allowed_branches, access): None/"full" for view-all, assigned list/"director"
    (multi-store view) when branches are assigned, else the stationed branch/"manager" or "employee"."""
    if can_view_all:
        return None, "full"
    assigned = [str(b).upper() for b in (assigned_branches or []) if b]
    if assigned:
        # pt.408 — the stationed store stays visible alongside the assigned ones (the Permission Center shows it as a
        # locked tick); HO / head office is not a selling store so it adds nothing
        home = (branch_id or "").upper()
        if home and home not in ("HO", "HEAD OFFICE", "HEADOFFICE"):
            assigned = list(dict.fromkeys([home] + assigned))
        return assigned, "director"
    return ([branch_id] if branch_id else None), ("manager" if role == "manager" else "employee")


async def role_scope(role: str, employee_id: str, branch_id: str, assigned_branches: list,
                     can_view_all: bool = False, portal_branches: Optional[list] = None) -> Optional[list]:
    """pt.454 — THE branch-access rule for sales data (one answer for the dashboard, karat trend and targets).
    None = every store. Order of precedence:
      1. "All branches" (Permission Center `can_view_all_branches`) or a management / leadership role → every store;
         a stale Portal-Access store list can never narrow such a user (Tharique 107 had all 8 stores granted but a
         5-store Portal list from 2025 hid AL QUOZ and MEENA BAZAR).
      2. HR / HOD (management without leadership): the Portal-Access list, when set, NARROWS them (branch accountants).
      3. Directors: stores they DIRECT ∪ Permission-Center assignments ∪ Portal-Access list (grants add up, newest wins
         by inclusion; the stationed branch only as a last resort).
      4. Managers / employees: stationed store ∪ Permission-Center assignments ∪ Portal-Access list."""
    pb = [str(b).upper() for b in (portal_branches or []) if b]
    if can_view_all or role in LEADERSHIP_ROLES:
        return None
    if role in MANAGEMENT_ROLES:
        return pb or None
    if role in DIRECTOR_ROLES:
        from helpers.branch_scope import get_director_branch_codes
        _directed = await get_director_branch_codes(db, employee_id)
        combined = list(dict.fromkeys([str(b).upper() for b in (assigned_branches or []) if b] + _directed + pb))
        return combined if combined else ([branch_id] if branch_id else None)
    granted, _ = granted_scope(role, branch_id, assigned_branches, can_view_all)
    if granted is None:
        return None
    return list(dict.fromkeys([str(b).upper() for b in granted if b] + pb))


def expand_branch_spellings(allowed: Optional[list], sales_branches) -> Optional[list]:
    """pt.454 — every DB spelling of the allowed stores, by CANONICAL identity only (aliases, spacing, 'AL ' prefix).
    The old substring heuristic leaked SILVER-MUSSAFAH to anyone allowed MUSAFFAH."""
    if allowed is None:
        return None
    canon = {normalize_branch(b) for b in allowed if b}
    out = {str(b).upper() for b in allowed if b}
    for c in canon:
        out.update(str(v).upper() for v in get_all_variants(c))
    for sb in sales_branches or []:
        if sb and normalize_branch(sb) in canon:
            out.add(str(sb).upper())
    return sorted(out)


async def resolve_effective_branches(role: str, employee_id: str, branch_id: str,
                                     assigned_branches: list, portal_branches: list,
                                     branch: Optional[str], can_view_all: bool = False):
    """-> (allowed_branches, effective_branches). allowed = `role_scope` (None = every store); effective = allowed ∩
    user-selected branches, expanded to every DB spelling ([] = no access). (pt.303 — shared by /v2/dashboard and
    /v2/karat-trend so both scope identically; pt.454 — one rule, see `role_scope`.)"""
    allowed_branches = await role_scope(role, employee_id, branch_id, assigned_branches, can_view_all, portal_branches)
    if allowed_branches is not None:
        allowed_branches = expand_branch_spellings(allowed_branches, await db[SALES_COL].distinct("branch"))

    # Apply branch filter (user-selected, supports comma-separated multi-select)
    # User sends canonical names; expand them to all DB variants for querying
    effective_branches = allowed_branches
    if branch:
        selected_canonical = [b.strip().upper() for b in branch.split(",") if b.strip()]
        # Expand each canonical name to all its DB variants
        expanded_selected = set()
        for cn in selected_canonical:
            expanded_selected.update(get_all_variants(cn))
        if allowed_branches is None:
            effective_branches = list(expanded_selected)
        else:
            allowed_set = set(allowed_branches)
            effective_branches = [b for b in expanded_selected if b in allowed_set]
            if not effective_branches:
                effective_branches = []

    return allowed_branches, effective_branches


async def branch_match_clause(effective_branches: Optional[list]) -> Optional[dict]:
    """`branch` match for `effective_branches` (None → every store except HO / inactive);
    None when the caller has no access to the selection."""
    if effective_branches is not None:
        if len(effective_branches) == 0:
            return None
        if len(effective_branches) == 1:
            return {"branch": effective_branches[0]}
        return {"branch": {"$in": effective_branches}}
    # v213.51 — sales aggregations must NOT include the HO branch (head-office is
    # not a retail store); v213.70 — inactive branches are likewise excluded.
    excluded_branches = {"HO", "HEAD OFFICE", "HEADOFFICE"}
    excluded_branches.update(await get_inactive_branch_aliases())
    return {"branch": {"$nin": list(excluded_branches)}}


# ============================================================================
# pt.358 — the staff "My Performance" card's per-person math, factored out so
# the 3-way reconciliation (Staff Card ↔ Incentive Audit ↔ Payout Sheet) can
# recompute EVERY salesperson exactly the way their own card does.
# ============================================================================
async def resolve_card_target(sales_person: str, year: int, month: int, employee_id: Optional[str],
                              month_targets: Optional[list] = None, branch_by_id: Optional[dict] = None) -> tuple:
    """(sales_target, gp_target) exactly as the card resolves them: target rows for
    (year, month) saved under this employee_id (pt.299 — the id is the identity, so a
    POS spelling such as 'NITHYALAKSHMI M' still finds the HR-named target) or under
    the POS name — prefer the id match, then the user's HR branch (v206: an orphan
    stub in another branch must not shadow the real row), then a non-zero GP
    target, then a non-zero sales target.
    `month_targets` / `branch_by_id` = optional prefetched month rows / {employee_id: branch_id}
    so bulk callers (staff_card_rows) avoid 2 round-trips per seller."""
    from helpers.branch_scope import normalize_branch as _nb_v206
    if month_targets is not None:
        candidate_targets = [t for t in month_targets
                             if t.get("employee_name") == sales_person or (employee_id and str(t.get("employee_id") or "") == str(employee_id))]
    else:
        _or = [{"employee_name": sales_person}]
        if employee_id:
            _or.append({"employee_id": str(employee_id)})
        candidate_targets = await db[EMP_TARGETS_COL].find(
            {"year": year, "month": month, "$or": _or}, {"_id": 0}).to_list(None)
    if not candidate_targets:
        return 0.0, 0.0
    _user_branch = ""
    if employee_id:
        if branch_by_id is not None:
            _user_branch = _nb_v206(branch_by_id.get(str(employee_id)) or "")
        else:
            _user_doc = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "branch_id": 1}) or {}
            _user_branch = _nb_v206(_user_doc.get("branch_id") or "")

    def _score(d):
        sc = 0
        if employee_id and str(d.get("employee_id") or "") == str(employee_id):
            sc += 1000
        if _user_branch and (d.get("branch") or "").upper() == _user_branch:
            sc += 100
        if float(d.get("gp_target_amount") or 0) > 0:
            sc += 10
        if float(d.get("target_amount") or 0) > 0:
            sc += 5
        return sc

    candidate_targets.sort(key=_score, reverse=True)
    doc = candidate_targets[0]
    return float(doc.get("target_amount", 0) or 0), float(doc.get("gp_target_amount", 0) or 0)


def card_sales_data(art_rows: list, total_bills: int) -> tuple:
    """calc_incentive inputs (`sd`) + the Gold / Diamond display split from per-article
    rows {_id: article_type, gross_wt, sales_amount, collected_making, gp, pieces}.
    gold = GJW + GCGB; diamond bucket = DJW + PTJW + UDJW + PRJW + silver (pt.252)."""
    sd = {"gold_gjw_wt": 0.0, "diamond_making": 0.0, "precious_making": 0.0, "uncut_making": 0.0,
          "gold_gp": 0.0, "diamond_gp": 0.0, "precious_gp": 0.0, "uncut_gp": 0.0,
          "total_pieces": 0, "total_bills": total_bills or 0}
    mix = {"gold_sales": 0.0, "gold_wt": 0.0, "gold_profit": 0.0, "diamond_sales": 0.0, "diamond_wt": 0.0, "diamond_profit": 0.0}
    for r in art_rows:
        cat = r.get("_id")
        sd["total_pieces"] += int(r.get("pieces", 0) or 0)
        r_wt = r.get("gross_wt", 0) or 0
        r_sales = r.get("sales_amount", 0) or 0
        r_gp = r.get("gp", 0) or 0
        if cat in ("GJW", "GCGB"):
            mix["gold_sales"] += r_sales
            mix["gold_wt"] += r_wt
            mix["gold_profit"] += r_gp
            sd["gold_gjw_wt"] += r_wt
            sd["gold_gp"] += r_gp
        elif cat in ("DJW", "PTJW", "UDJW", "PRJW") or cat in SILVER_TYPES:
            mix["diamond_sales"] += r_sales
            mix["diamond_wt"] += r_wt
            mix["diamond_profit"] += r_gp
            if cat == "DJW" or cat in SILVER_TYPES:
                sd["diamond_making"] += r.get("collected_making", 0) or 0
                sd["diamond_gp"] += r_gp
            elif cat == "PTJW":
                # pt.358 — platinum GP pays at the diamond rate (same as core._add_metrics)
                sd["diamond_gp"] += r_gp
            elif cat == "PRJW":
                sd["precious_making"] += r.get("collected_making", 0) or 0
                sd["precious_gp"] += r_gp
            elif cat == "UDJW":
                sd["uncut_making"] += r.get("collected_making", 0) or 0
                sd["uncut_gp"] += r_gp
    return sd, mix


async def staff_card_rows(year: int, month: int) -> dict:
    """{UPPER salesperson: {employee_id, name, branch, gp, sales, sales_target, gp_target,
    achievement_pct, direct, eligible}} — every seller's figures exactly as THEIR card
    computes them (company-wide /v2/dashboard leaderboard GP + card target lookup +
    card incentive inputs → calc_incentive)."""
    import calendar
    from helpers.salesperson_match import resolve_salesperson_codes
    board = await get_dashboard_v2(employee_id="superadmin", period="month", year=year, month=month,
                                   from_date=None, to_date=None, branch=None, article_type=None)
    people = board.get("salespeople") or []
    date_from = f"{year}-{month:02d}-01"
    date_to = f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]}"
    _inc = await incentive_gp_expr(date_from, date_to)
    art_by_sp: dict = {}
    for r in await db[SALES_COL].aggregate([
        {"$match": {"date": {"$gte": date_from, "$lte": date_to}}},
        {"$addFields": {"_row_gp": _inc}},
        {"$group": {"_id": {"sp": "$sales_person", "art": "$article_type"}, "gross_wt": {"$sum": "$gross_wt"},
                    "sales_amount": {"$sum": "$sales_amount"}, "collected_making": {"$sum": "$collected_making"},
                    "gp": {"$sum": "$_row_gp"}, "pieces": {"$sum": {"$ifNull": ["$pcs", 0]}}}},
    ]).to_list(None):
        art_by_sp.setdefault(r["_id"]["sp"], []).append({**r, "_id": r["_id"]["art"]})
    codes = await resolve_salesperson_codes(db, [p["sales_person"] for p in people])
    setting = await get_incentive_setting()
    month_targets = await db[EMP_TARGETS_COL].find({"year": year, "month": month}, {"_id": 0}).to_list(None)
    branch_by_id = {str(u["employee_id"]): u.get("branch_id") or ""
                    async for u in db.users.find({"employee_id": {"$ne": None}}, {"_id": 0, "employee_id": 1, "branch_id": 1})}
    out: dict = {}
    for p in people:
        name = p["sales_person"]
        eid = (codes.get(name) or {}).get("code")
        sales_t, gp_t = await resolve_card_target(name, year, month, eid, month_targets, branch_by_id)
        sd, _mix = card_sales_data(art_by_sp.get(name, []), p.get("total_bills", 0))
        ach = (p["total_sales"] / sales_t * 100) if sales_t > 0 else 0
        gp_ach = (p["total_profit"] / gp_t * 100) if gp_t > 0 else 0
        slab_pct = ach if sales_t > 0 else gp_ach
        inc = calc_incentive(slab_pct, sd, setting)
        out[" ".join(name.upper().split())] = {
            "employee_id": eid, "name": name, "branch": p.get("branch"), "gp": round(p["total_profit"], 2), "sales": round(p["total_sales"], 2),
            "sales_target": round(sales_t, 2), "gp_target": round(gp_t, 2), "achievement_pct": round(slab_pct, 1),
            "direct": round(float(inc.get("direct_to_staff") or 0), 2), "eligible": bool(inc.get("eligible")),
        }
    return out


@router.get("/v2/dashboard")
async def get_dashboard_v2(
    employee_id: str = Query(...),
    period: str = Query("year", description="year, month, or custom"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD for custom range"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD for custom range"),
    branch: Optional[str] = Query(None),
    article_type: Optional[str] = Query(None, description="GJW,GCGB,DJW,PRJW,UDJW"),
    purity: Optional[str] = Query(None, description="14K,18K,22K,24K — multi CSV"),
):
    """
    Enhanced sales dashboard with flexible date filtering and KPI summary.
    Supports year, month, or custom date range.
    """
    import calendar

    # v.pt230 — serve a recent identical response instantly (see _V2_CACHE).
    _v2_key = v2_cache_key(employee_id, period, year, month, from_date, to_date,
                           branch, article_type, purity)
    _v2_hit = _V2_CACHE.get(_v2_key)
    if _v2_hit and (_tva_time.time() - _v2_hit[0]) < (_V2_WARM_TTL if _v2_key in _V2_WARM_KEYS else _V2_TTL):
        return _v2_hit[1]

    # Lookup user
    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "assigned_branches": 1, "can_view_all_branches": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = (user.get("role") or "employee").lower()
    user_name = (user.get("name") or "").upper()
    branch_id = (user.get("branch_id") or "").upper()
    assigned_branches = user.get("assigned_branches") or []
    # Portal-access branch scope — if the user has a non-empty
    # `portal_branches` list (set via the Portal Access modal), tighten
    # the visible branches to that list. Designed for per-branch
    # accountants: they see only their assigned branch(es) in the Sales
    # Dashboard. Loaded lazily here to keep the main projection clean.
    pb_doc = await db["users"].find_one(
        {"employee_id": employee_id}, {"_id": 0, "portal_branches": 1}
    )
    portal_branches = [(b or "").upper() for b in ((pb_doc or {}).get("portal_branches") or []) if b]

    # Determine date range
    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from = from_date
        date_to = to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        # Default: full year
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    allowed_branches, effective_branches = await resolve_effective_branches(
        role, employee_id, branch_id, assigned_branches, portal_branches, branch, bool(user.get("can_view_all_branches")))

    # Build match filter
    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to}
    }
    _bm = await branch_match_clause(effective_branches)
    if _bm is None:
        return {"access": "none", "reason": "No access to selected branch"}
    match_filter.update(_bm)

    if article_type:
        types = [t.strip().upper() for t in article_type.split(",") if t.strip()]
        if types:
            match_filter["article_type"] = {"$in": types}

    # v213.66 — Purity multi-select filter. Values 14K / 18K / 22K / 24K
    # match the canonical karat tags written by the Excel upload pipeline.
    # v213.71 — Defensive: this function is invoked from FastAPI as an HTTP
    # route AND directly from internal callers (e.g. export-report-direct).
    # Internal callers don't pass `purity`, so the Query(None) default leaks
    # through as a Query OBJECT (not None). Guard with isinstance(str) so
    # the wrong-type case is a no-op instead of an AttributeError 500.
    if isinstance(purity, str) and purity:
        purities = [p.strip().upper().replace("KT", "K") for p in purity.split(",") if p.strip()]
        if purities:
            match_filter["purity"] = {"$in": purities}

    # Aggregate: by salesperson + article type + branch
    # pt.356 — the per-SALESPERSON GP (by_sp → leaderboard + staff "My
    # Performance" card) sums the SHARED salesman-incentive expression
    # (helpers.incentive_exempt.incentive_gp_expr): exempt / zero-making
    # protection AND the implausible-GP guard. Gold rows used to bypass the
    # guard here, so one corrupt ~85 %-GP bill inflated a seller's GP on the
    # staff card while the Audit / Payout Sheet counted it as 0. The STORE
    # totals (by_branch / gold_weight) stay TRUE store GP.
    _inc_gp_expr = await incentive_gp_expr(date_from, date_to)
    _facet_defs = {
            "by_sp": [
                {"$group": {
                    "_id": {"sp": "$sales_person", "branch": "$branch"},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "net_wt": {"$sum": "$net_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "collected_making": {"$sum": "$collected_making"},
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                    "inc_profit": {"$sum": _inc_gp_expr},
                    # pt.466 — silver grams per seller, so reports keep them out of the gold weight
                    "silver_wt": {"$sum": {"$cond": [{"$in": ["$article_type", list(SILVER_TYPES)]}, "$gross_wt", 0]}},
                }}
            ],
            "by_article": [
                {"$group": {
                    "_id": "$article_type",
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                    "collected_making": {"$sum": "$collected_making"},
                    "making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "stone_collected": {"$sum": {"$ifNull": ["$stone_collected", 0]}},
                    "stone_cost": {"$sum": {"$ifNull": ["$stone_cost", 0]}},
                }},
                {"$sort": {"sales_amount": -1}}
            ],
            "by_branch": [
                {"$group": {
                    "_id": "$branch",
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                    "salespeople": {"$addToSet": "$sales_person"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    # v209 (15/05/2026): sum the NET column too so per-branch
                    # consumers can use the post-discount figure when the
                    # label says "Turnover (Net)". Without this the PDF
                    # Branch-wise Performance table showed pre-discount
                    # AED 1,575,229.06 while the header/KPI Summary already
                    # used the AED 1,509,470.63 net total.
                    "net_amount": {"$sum": "$net_amount"},
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                    "gold_collected_making": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, "$collected_making", 0]}},
                    "gold_making_cost": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, {"$ifNull": ["$making_cost", 0]}, 0]}},
                    "gold_stone_collected": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, {"$ifNull": ["$stone_collected", 0]}, 0]}},
                    "gold_stone_cost": {"$sum": {"$cond": [{"$in": ["$article_type", ["GJW", "GCGB"]]}, {"$ifNull": ["$stone_cost", 0]}, 0]}},
                    # v.pt29: guarded studded GP (matches KPI Summary) — see by_sp facet note.
                    "studded_profit": {"$sum": {"$cond": [{"$in": ["$article_type", ["DJW", "PRJW", "UDJW", "PTJW"]]}, GUARDED_RAW_GP_EXPR, 0]}},
                    # pt.252 — silver GP from the Profit column (was making-margin in pt.243).
                    "silver_profit": {"$sum": {"$cond": [{"$in": ["$article_type", list(SILVER_TYPES)]}, GUARDED_RAW_GP_EXPR, 0]}},
                    "silver_wt": {"$sum": {"$cond": [{"$in": ["$article_type", list(SILVER_TYPES)]}, "$gross_wt", 0]}},
                }},
                {"$sort": {"sales_amount": -1}}
            ],
            "gold_weight": [
                # pt.252 — silver (SJW/SCSB) rides in gold files (file_type="gold") but is
                # NOT gold: its grams and its GP are reported separately (silver facet).
                {"$match": {"$and": [
                    {"$or": [
                        {"article_type": {"$in": list(GOLD_WEIGHT_TYPES)}},
                        {"file_type": "gold"}
                    ]},
                    {"article_type": {"$nin": list(SILVER_TYPES)}},
                ]}},
                {"$group": {
                    "_id": None,
                    "total_gold_wt": {"$sum": "$gross_wt"},
                    "gold_collected_making": {"$sum": "$collected_making"},
                    "gold_making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "gold_stone_collected": {"$sum": {"$ifNull": ["$stone_collected", 0]}},
                    "gold_stone_cost": {"$sum": {"$ifNull": ["$stone_cost", 0]}},
                    # v212.0 (16/05/2026): gross "Making Amt." (charged to customer) so we
                    # can compute Gold Making Discount = (making_amount − collected_making).
                    "gold_making_amount": {"$sum": {"$ifNull": ["$making_amount", 0]}},
                }}
            ],
            # v212.0 (16/05/2026): per-article (GJW vs GCGB) Gold Making Discount.
            # User explicitly asked to "Also split GJW vs GCGB separately" so directors
            # can see which line (Jewellery vs Coins/Bars) is being discounted more
            # aggressively. Pre-fix the dashboard only exposed a combined "Gold GP" view.
            # v213.82 — Also collect making_cost + net_amount so the
            # downstream payload can compute "Making %" (= making_profit /
            # net_amount × 100), the same KPI shown in the mobile app's
            # Gross Profit Breakdown modal. User explicitly asked to swap
            # the "Collected %" column for "Making %" in the PDF.
            "gold_making_discount_by_article": [
                {"$match": {"article_type": {"$in": ["GJW", "GCGB"]}}},
                {"$group": {
                    "_id": "$article_type",
                    "making_amount": {"$sum": {"$ifNull": ["$making_amount", 0]}},
                    "collected_making": {"$sum": "$collected_making"},
                    "making_cost":      {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "net_amount":       {"$sum": {"$ifNull": ["$net_amount", 0]}},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                }},
                {"$sort": {"making_amount": -1}}
            ],
            # v212.0 (16/05/2026): per-branch Gold Making Discount. User asked for
            # this so directors can spot branches that systematically over-discount
            # (e.g., one branch giving 60% off making vs the chain's 30% baseline).
            "gold_making_discount_by_branch": [
                {"$match": {"article_type": {"$in": ["GJW", "GCGB"]}}},
                {"$group": {
                    "_id": {"branch": "$branch", "article_type": "$article_type"},
                    "making_amount": {"$sum": {"$ifNull": ["$making_amount", 0]}},
                    "collected_making": {"$sum": "$collected_making"},
                    "making_cost":      {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "net_amount":       {"$sum": {"$ifNull": ["$net_amount", 0]}},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                }},
            ],
            # pt.294 — per-branch Studded discount (Diamond charge / making based) for the
            # "Studded Discount" PDF section that mirrors the Gold Making Discount table.
            "studded_discount_by_branch": [
                {"$match": {"article_type": {"$in": list(STUDDED_TYPES)}}},
                {"$group": {
                    "_id": {"branch": "$branch", "article_type": "$article_type"},
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                    "collected_making": {"$sum": "$collected_making"},
                    "discount": {"$sum": {"$ifNull": ["$discount", 0]}},
                    "diamond_charge": {"$sum": {"$ifNull": ["$diamond_charge", 0]}},
                    "diamond_charge_collected": {"$sum": {"$ifNull": ["$diamond_charge_collected", 0]}},
                    "net_amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
                }},
            ],
            "diamond_profit": [
                {"$match": {"file_type": {"$ne": "gold"}}},
                {"$group": {
                    "_id": None,
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                }}
            ],
            # pt.252 — silver GP = source Profit column (net − total cost), like
            # diamond; NOT the gold making-margin formula. Weight kept separate.
            "silver": [
                {"$match": {"article_type": {"$in": list(SILVER_TYPES)}}},
                {"$group": {
                    "_id": None,
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "net_amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                }}
            ],
            # pt.272 — Silver Split View: SJW vs SCSB and per-purity slices for the drill-down.
            "silver_split": [
                {"$match": {"article_type": {"$in": list(SILVER_TYPES)}}},
                {"$group": {
                    "_id": {"article": "$article_type", "purity": {"$ifNull": ["$purity", ""]}},
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "net_amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
                    "pcs": {"$sum": {"$ifNull": ["$pcs", 0]}},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                }}
            ],
            "studded_breakdown": [
                {"$match": {"article_type": {"$in": list(STUDDED_TYPES)}}},
                {"$group": {
                    "_id": "$article_type",
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                    "collected_making": {"$sum": "$collected_making"},
                    "making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "discount": {"$sum": {"$ifNull": ["$discount", 0]}},
                    "diamond_charge": {"$sum": {"$ifNull": ["$diamond_charge", 0]}},
                    "diamond_charge_collected": {"$sum": {"$ifNull": ["$diamond_charge_collected", 0]}},
                    "net_amount": {"$sum": "$net_amount"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                }},
                {"$sort": {"profit": -1}}
            ],
            "branch_gold_purity": [
                {"$match": {"article_type": {"$in": ["GJW", "GCGB"]}}},
                {"$group": {
                    "_id": {"branch": "$branch", "purity": "$purity"},
                    "net_amount": {"$sum": "$net_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "collected_making": {"$sum": "$collected_making"},
                    "making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "stone_collected": {"$sum": {"$ifNull": ["$stone_collected", 0]}},
                    "stone_cost": {"$sum": {"$ifNull": ["$stone_cost", 0]}},
                    "discount": {"$sum": {"$ifNull": ["$discount", 0]}},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                }},
                {"$sort": {"net_amount": -1}}
            ],
            "branch_studded_articles": [
                {"$match": {"article_type": {"$in": ["DJW", "PRJW", "UDJW", "PTJW"]}}},
                {"$group": {
                    "_id": {"branch": "$branch", "article_type": "$article_type"},
                    "net_amount": {"$sum": "$net_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                }},
                {"$sort": {"net_amount": -1}}
            ],
            "overall": [
                {"$group": {
                    "_id": None,
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                    "branches": {"$addToSet": "$branch"},
                    "dates": {"$addToSet": "$date"},
                    "return_invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$invoice_no", "$$REMOVE"]}},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "collected_making": {"$sum": "$collected_making"},
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                }}
            ],
            "gold_invoices": [
                {"$match": {"article_type": {"$in": list(GOLD_WEIGHT_TYPES)}}},
                {"$group": {"_id": None, "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}}}},
            ],
            "studded_invoices": [
                {"$match": {"article_type": {"$in": list(STUDDED_TYPES)}}},
                {"$group": {"_id": None, "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}}}},
            ],
            "gold_by_purity": [
                {"$match": {"article_type": {"$in": list(GOLD_WEIGHT_TYPES)}}},
                {"$group": {
                    "_id": "$purity",
                    "net_amount": {"$sum": "$net_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "collected_making": {"$sum": "$collected_making"},
                    "making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
                    "stone_collected": {"$sum": {"$ifNull": ["$stone_collected", 0]}},
                    "stone_cost": {"$sum": {"$ifNull": ["$stone_cost", 0]}},
                    "discount": {"$sum": {"$ifNull": ["$discount", 0]}},
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                }},
                {"$sort": {"net_amount": -1}}
            ],
            # pt.43 — Coins/Bars (GCGB) split by purity so leadership can see
            # how much of the coins line is 24K vs 22K (net turnover + weight).
            "gcgb_by_purity": [
                {"$match": {"article_type": "GCGB"}},
                {"$group": {
                    "_id": "$purity",
                    "net_amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
                    "gross_wt": {"$sum": {"$ifNull": ["$gross_wt", 0]}},
                }},
                {"$sort": {"net_amount": -1}}
            ],
            "studded_by_purity": [
                {"$match": {"article_type": {"$in": list(STUDDED_TYPES)}}},
                {"$group": {
                    "_id": "$purity",
                    "net_amount": {"$sum": "$net_amount"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "discount": {"$sum": {"$ifNull": ["$discount", 0]}},
                    "profit": {"$sum": GUARDED_RAW_GP_EXPR},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                }},
                {"$sort": {"profit": -1}}
            ]
    }

    # v.pt230 (2026-06) — Performance fix. The former monolithic $facet ran ~16
    # heavy $addToSet groups back-to-back on the same 35k-doc scan (~62s cold,
    # ingress-502 risk under concurrency). We now run each branch as its OWN
    # aggregation CONCURRENTLY (asyncio.gather). Grouping logic / numbers are
    # byte-for-byte identical — only the execution is parallelised (~62s → ~11s
    # cold, ~7s warm). allowDiskUse lets the big $addToSet sets spill safely.
    async def _run_facet_branch(_key, _sub):
        _rows = await db[SALES_COL].aggregate(
            [{"$match": match_filter}] + _sub, allowDiskUse=True
        ).to_list(None)
        return _key, _rows

    _facet_pairs = await asyncio.gather(
        *[_run_facet_branch(_k, _v) for _k, _v in _facet_defs.items()]
    )
    facets = {_k: _v for _k, _v in _facet_pairs}

    overall = facets.get("overall", [{}])[0] if facets.get("overall") else {}
    gold_wt_data = facets.get("gold_weight", [{}])[0] if facets.get("gold_weight") else {}
    diamond_profit_data = facets.get("diamond_profit", [{}])[0] if facets.get("diamond_profit") else {}

    total_invoices = len(overall.get("invoices", []))
    total_returns = len(overall.get("return_invoices", []))
    total_sales = round(overall.get("sales_amount", 0), 2)
    # Gross Profit = Gold Making Profit + Gold Stone Profit + Diamond/Studded Profit
    gold_collected = round(gold_wt_data.get("gold_collected_making", 0), 2)
    gold_cost = round(gold_wt_data.get("gold_making_cost", 0), 2)
    # v212.0 (16/05/2026): gross Making Amt. — pair with gold_collected to get
    # the Gold Making Discount (amount waived from the price tag at the till).
    gold_making_amount_total = round(gold_wt_data.get("gold_making_amount", 0), 2)
    gold_making_profit = round(gold_collected - gold_cost, 2)
    gold_stone_collected = round(gold_wt_data.get("gold_stone_collected", 0), 2)
    gold_stone_cost_val = round(gold_wt_data.get("gold_stone_cost", 0), 2)
    gold_stone_profit = round(gold_stone_collected - gold_stone_cost_val, 2)
    gold_gross_profit = round(gold_making_profit + gold_stone_profit, 2)
    diamond_profit = round(diamond_profit_data.get("profit", 0), 2)
    # pt.252 — silver reported on its own (Profit column), no longer inside gold.
    silver_data = facets.get("silver", [{}])[0] if facets.get("silver") else {}
    silver_profit = round(silver_data.get("profit", 0), 2)
    silver_weight = round(silver_data.get("gross_wt", 0), 3)
    silver_turnover = round(silver_data.get("net_amount", 0), 2)
    silver_bills = len(silver_data.get("invoices", []))
    silver_split = _build_silver_split(facets.get("silver_split", []))
    total_profit = round(gold_gross_profit + diamond_profit + silver_profit, 2)
    total_gold_weight = round(gold_wt_data.get("total_gold_wt", 0), 3)
    # Gross Weight = only GJW + GCGB (gold items)
    total_gross_wt = total_gold_weight

    # Average Sale = Total Sales / Number of days that have actual data
    data_dates = overall.get("dates", [])
    num_data_days = len([d for d in data_dates if d]) if data_dates else 0
    # Fallback: use calendar days if no distinct dates available
    if num_data_days == 0:
        from datetime import date as date_type
        try:
            d_from = date_type.fromisoformat(date_from)
            d_to = date_type.fromisoformat(date_to)
            num_data_days = max((d_to - d_from).days + 1, 1)
        except Exception:
            num_data_days = 1

    turnover_net = round(overall.get("net_amount", 0), 2)
    avg_sale = round(total_sales / num_data_days, 2) if total_sales > 0 else 0
    avg_turnover = round(turnover_net / num_data_days, 2) if turnover_net > 0 else 0
    avg_weight = round(total_gold_weight / num_data_days, 3) if total_gold_weight > 0 else 0

    # Breakdown computations
    by_article_data = facets.get("by_article", [])
    gold_invoices_data = facets.get("gold_invoices", [{}])[0] if facets.get("gold_invoices") else {}
    studded_invoices_data = facets.get("studded_invoices", [{}])[0] if facets.get("studded_invoices") else {}

    # Turnover breakdown (gold vs studded)
    gold_turnover = round(sum(a.get("net_amount", 0) for a in by_article_data if a["_id"] in GOLD_WEIGHT_TYPES), 2)
    studded_turnover = round(sum(a.get("net_amount", 0) for a in by_article_data if a["_id"] in STUDDED_TYPES), 2)

    # Gold weight breakdown (GJW vs GCGB)
    gjw_weight = round(sum(a.get("gross_wt", 0) for a in by_article_data if a["_id"] == "GJW"), 3)
    gcgb_weight = round(sum(a.get("gross_wt", 0) for a in by_article_data if a["_id"] == "GCGB"), 3)

    # Bills breakdown (unique invoices per category)
    gold_bills = len(gold_invoices_data.get("invoices", []))
    studded_bills = len(studded_invoices_data.get("invoices", []))

    # Studded value and breakdown
    studded_value = round(sum(a.get("net_amount", 0) for a in by_article_data if a["_id"] in STUDDED_TYPES), 2)
    studded_breakdown = {
        ARTICLE_LABELS.get(a["_id"], a["_id"]): round(a.get("net_amount", 0), 2)
        for a in by_article_data if a["_id"] in STUDDED_TYPES
    }

    # Studded profit breakdown by article type (DJW, PRJW, UDJW, PTJW) — with making/discount/diamond data
    studded_profit_data = facets.get("studded_breakdown", [])
    studded_profit_breakdown = {}
    for sb in studded_profit_data:
        label = ARTICLE_LABELS.get(sb["_id"], sb["_id"])
        article_code = sb["_id"]
        sb_net = sb.get("net_amount", 0)
        sb_collected_making = sb.get("collected_making", 0)
        sb_making_cost = sb.get("making_cost", 0)
        sb_making = round(sb_collected_making - sb_making_cost, 2)
        sb_discount = round(sb.get("discount", 0), 2)
        sb_diamond_charge = round(sb.get("diamond_charge", 0), 2)
        sb_diamond_collected = round(sb.get("diamond_charge_collected", 0), 2)
        sb_diamond_discount = round(sb_diamond_charge - sb_diamond_collected, 2) if sb_diamond_charge > 0 else 0

        # Per-article discount logic:
        # DJW: Diamond Disc % (diamond charge based) — Making Profit NOT reliable for DJW
        # PRJW/UDJW: MC Disc % (discount / collected_making) + Net Disc %
        # PTJW: Net Disc % only
        if article_code == "DJW":
            special_pct = round(sb_diamond_discount / sb_diamond_charge * 100, 2) if sb_diamond_charge > 0 else 0
            special_label = "Dm"
        elif article_code in ("PRJW", "UDJW"):
            # MC Disc % = discount / collected_making (making amount)
            special_pct = round(sb_discount / sb_collected_making * 100, 2) if sb_collected_making > 0 else 0
            special_label = "MC"
        else:  # PTJW or other — Net Disc % only
            special_pct = 0
            special_label = "-"

        studded_profit_breakdown[label] = {
            "profit": round(sb.get("profit", 0), 2),
            "making_profit": sb_making,
            "discount": sb_discount,
            "net_amount": round(sb_net, 2),
            "diamond_charge": sb_diamond_charge,
            "diamond_charge_collected": sb_diamond_collected,
            "diamond_discount": sb_diamond_discount,
            "special_discount_pct": special_pct,
            "special_discount_label": special_label,
            "net_discount_pct": round(sb_discount / sb_net * 100, 2) if sb_net > 0 else 0,
            "making_profit_pct": round(sb_making / sb_net * 100, 2) if sb_net > 0 else 0,
            "discount_pct": round(sb_discount / sb_net * 100, 2) if sb_net > 0 else 0,
        }

    # Gold purity breakdown (22K, 18K, 24K, etc.) — with profit data
    gold_purity_data = facets.get("gold_by_purity", [])
    gold_purity_breakdown = {}
    for gp in gold_purity_data:
        purity_label = gp["_id"] or "OTHER"
        gp_making = round(gp.get("collected_making", 0) - gp.get("making_cost", 0), 2)
        gp_stone = round(gp.get("stone_collected", 0) - gp.get("stone_cost", 0), 2)
        gp_net = gp.get("net_amount", 0)
        gp_discount = round(gp.get("discount", 0), 2)
        gold_purity_breakdown[purity_label] = {
            "net_amount": round(gp_net, 2),
            "gross_wt": round(gp.get("gross_wt", 0), 3),
            "bills": len(gp.get("invoices", [])),
            "making_profit": gp_making,
            "stone_profit": gp_stone,
            "total_profit": round(gp_making + gp_stone, 2),
            "discount": gp_discount,
            "making_profit_pct": round(gp_making / gp_net * 100, 2) if gp_net > 0 else 0,
            # pt.296 — Gold GP % = (Making GP + Stone GP) / Net Sales
            "gp_pct": round((gp_making + gp_stone) / gp_net * 100, 2) if gp_net > 0 else 0,
            "discount_pct": round(gp_discount / gp_net * 100, 2) if gp_net > 0 else 0,
        }
        # pt.297 — per-karat colour tier (green / amber / red) from Settings → GP Thresholds
        gold_purity_breakdown[purity_label]["gp_tier"] = _gp_tier_for(purity_label, gold_purity_breakdown[purity_label]["gp_pct"]) if gp_net > 0 else None

    # pt.43 — Coins/Bars (GCGB) purity split (24K vs 22K) for the "of which
    # 24K" sub-figure under the Coins & Bars line on the Sales Dashboard.
    coins_purity_breakdown = {}
    coins_turnover = 0.0
    coins_weight = 0.0
    for cp in facets.get("gcgb_by_purity", []):
        purity_label = cp["_id"] or "OTHER"
        cp_net = round(cp.get("net_amount", 0), 2)
        cp_wt = round(cp.get("gross_wt", 0), 3)
        coins_purity_breakdown[purity_label] = {"net_amount": cp_net, "gross_wt": cp_wt}
        coins_turnover += cp_net
        coins_weight += cp_wt
    coins_turnover = round(coins_turnover, 2)
    coins_weight = round(coins_weight, 3)

    # Studded purity breakdown (18K, 14K, etc.) — profit by karat
    studded_purity_data = facets.get("studded_by_purity", [])
    studded_purity_breakdown = {}
    for sp in studded_purity_data:
        purity_label = sp["_id"] or "OTHER"
        sp_net = sp.get("net_amount", 0)
        sp_discount = round(sp.get("discount", 0), 2)
        studded_purity_breakdown[purity_label] = {
            "net_amount": round(sp_net, 2),
            "gross_wt": round(sp.get("gross_wt", 0), 3),
            "bills": len(sp.get("invoices", [])),
            "profit": round(sp.get("profit", 0), 2),
            "discount": sp_discount,
            "discount_pct": round(sp_discount / sp_net * 100, 2) if sp_net > 0 else 0,
        }

    # Averages per data day
    avg_studded = round(studded_value / num_data_days, 2) if num_data_days > 0 and studded_value > 0 else 0
    avg_bills = round(total_invoices / num_data_days, 1) if num_data_days > 0 and total_invoices > 0 else 0
    avg_gold_turnover = round(gold_turnover / num_data_days, 2) if num_data_days > 0 and gold_turnover > 0 else 0
    avg_studded_turnover = round(studded_turnover / num_data_days, 2) if num_data_days > 0 and studded_turnover > 0 else 0
    avg_gjw_weight = round(gjw_weight / num_data_days, 3) if num_data_days > 0 and gjw_weight > 0 else 0
    avg_gcgb_weight = round(gcgb_weight / num_data_days, 3) if num_data_days > 0 and gcgb_weight > 0 else 0
    avg_gold_bills = round(gold_bills / num_data_days, 1) if num_data_days > 0 and gold_bills > 0 else 0
    avg_studded_bills = round(studded_bills / num_data_days, 1) if num_data_days > 0 and studded_bills > 0 else 0
    avg_studded_breakdown = {
        name: round(val / num_data_days, 2) if num_data_days > 0 else 0
        for name, val in studded_breakdown.items()
    }

    # KPI Summary
    kpi = {
        "total_sales": total_sales,
        "total_turnover": total_sales,
        "turnover_net": turnover_net,
        "average_sale": avg_sale,
        "avg_turnover": avg_turnover,
        "avg_weight": avg_weight,
        "num_data_days": num_data_days,
        "total_gold_weight": total_gold_weight,
        "gross_profit": total_profit,
        "gold_making_profit": gold_making_profit,
        "gold_stone_profit": gold_stone_profit,
        "gold_stone_collected": gold_stone_collected,
        "gold_stone_cost": gold_stone_cost_val,
        "gold_gross_profit": gold_gross_profit,
        "gold_collected_making": gold_collected,
        "gold_making_cost": gold_cost,
        # v212.0 (16/05/2026): Gold Making Discount surface — combined +
        # GJW vs GCGB split + per-branch + threshold tier. User asked for
        # "Both Mobile/Web Dashboard tile + PDF cover KPI tile + drill-down
        # breakdowns" so the whole stack of values must ship together.
        "gold_making_discount": _build_gold_making_discount(
            gold_making_amount_total,
            gold_collected,
            facets.get("gold_making_discount_by_article", []),
            facets.get("gold_making_discount_by_branch", []),
        ),
        "diamond_profit": diamond_profit,
        "studded_profit_breakdown": studded_profit_breakdown,
        # pt.294 — Studded discount (combined + per-article + per-branch) for the PDF section.
        "studded_discount": _build_studded_discount(facets.get("studded_discount_by_branch", [])),
        # pt.252 — silver on its own line (GP = Profit column; grams excluded from Gold Wt).
        "silver_profit": silver_profit,
        "silver_weight": silver_weight,
        "silver_turnover": silver_turnover,
        "silver_bills": silver_bills,
        "silver_split": silver_split,
        "diamond_silver_value": studded_value,
        "studded_breakdown": studded_breakdown,
        "gold_turnover": gold_turnover,
        "gold_purity_breakdown": gold_purity_breakdown,
        "studded_purity_breakdown": studded_purity_breakdown,
        "studded_turnover": studded_turnover,
        "gjw_weight": gjw_weight,
        "gcgb_weight": gcgb_weight,
        # pt.43 — Coins/Bars (GCGB) turnover, weight + 24K/22K purity split.
        "coins_turnover": coins_turnover,
        "coins_weight": coins_weight,
        "coins_purity_breakdown": coins_purity_breakdown,
        "gold_bills": gold_bills,
        "studded_bills": studded_bills,
        "avg_studded": avg_studded,
        "avg_bills": avg_bills,
        "avg_gold_turnover": avg_gold_turnover,
        "avg_studded_turnover": avg_studded_turnover,
        "avg_gjw_weight": avg_gjw_weight,
        "avg_gcgb_weight": avg_gcgb_weight,
        "avg_gold_bills": avg_gold_bills,
        "avg_studded_bills": avg_studded_bills,
        "avg_studded_breakdown": avg_studded_breakdown,
        "total_collected_making": round(overall.get("collected_making", 0), 2),
        "total_bills": total_invoices,
        "total_returns": total_returns,
        "total_weight": total_gross_wt,
        "branches_count": len(overall.get("branches", [])),
        "total_salespeople": len(set(
            s["_id"]["sp"] for s in facets.get("by_sp", [])
        )),
    }

    # Hidden article types to exclude from display
    HIDDEN_ARTICLES = {"OTHER"}

    # Article breakdown (exclude hidden article types)
    # Gold types: profit = Making Profit + Stone Profit (no metal margin)
    # Studded types: profit = raw profit from DB
    article_breakdown = []
    for a in facets.get("by_article", []):
        if a["_id"] in HIDDEN_ARTICLES:
            continue
        if a["_id"] in GOLD_WEIGHT_TYPES:
            a_making = a.get("collected_making", 0) - a.get("making_cost", 0)
            a_stone = a.get("stone_collected", 0) - a.get("stone_cost", 0)
            corrected_profit = round(a_making + a_stone, 2)
        else:
            corrected_profit = round(a["profit"], 2)
        article_breakdown.append({
            "article_type": a["_id"],
            "label": ARTICLE_LABELS.get(a["_id"], a["_id"]),
            "bills": len(a.get("invoices", [])),
            "gross_wt": round(a["gross_wt"], 3),
            "sales_amount": round(a["sales_amount"], 2),
            "profit": corrected_profit,
            "is_gold": a["_id"] in GOLD_WEIGHT_TYPES,
        })

    # Branch breakdown — normalize and merge variants into canonical names
    # Gold types: profit = Making Profit + Stone Profit (no metal margin)
    branch_breakdown_map = {}
    for b in facets.get("by_branch", []):
        canonical = normalize_branch(b["_id"])
        if canonical not in branch_breakdown_map:
            branch_breakdown_map[canonical] = {
                "branch": canonical,
                "bills": 0,
                "salespeople": set(),
                "gross_wt": 0,
                "sales_amount": 0,
                "net_amount": 0,
                "profit": 0,
            }
        entry = branch_breakdown_map[canonical]
        entry["bills"] += len(b.get("invoices", []))
        entry["salespeople"].update(b.get("salespeople", []))
        entry["gross_wt"] += b["gross_wt"]
        entry["sales_amount"] += b["sales_amount"]
        # v209 (15/05/2026): also surface NET (post-discount) so the PDF
        # Branch-wise Performance table can show the same figure the KPI
        # Summary uses. Without this the report contradicted itself —
        # header & branch-table showed gross, summary showed net.
        entry["net_amount"] += b.get("net_amount", b["sales_amount"])
        # Corrected profit: gold = making + stone, studded = raw profit,
        # silver = raw Profit column (pt.252 — was making-margin in pt.243).
        b_gold_making = b.get("gold_collected_making", 0) - b.get("gold_making_cost", 0)
        b_gold_stone = b.get("gold_stone_collected", 0) - b.get("gold_stone_cost", 0)
        b_corrected_profit = (b_gold_making + b_gold_stone) + b.get("studded_profit", 0) + b.get("silver_profit", 0)
        entry["profit"] += b_corrected_profit
        entry["silver_profit"] = entry.get("silver_profit", 0) + b.get("silver_profit", 0)
        entry["silver_wt"] = entry.get("silver_wt", 0) + b.get("silver_wt", 0)

    # Per-branch studded value (sum of studded article NET amounts) — mirrors
    # the overall STUDDED VALUE KPI so the Branch-wise Performance table can
    # show each branch's studded contribution alongside Gold Wt. (v213.98)
    branch_studded_value_map = {}
    for _sv in facets.get("branch_studded_articles", []):
        _br_sv = normalize_branch(_sv["_id"]["branch"])
        branch_studded_value_map[_br_sv] = branch_studded_value_map.get(_br_sv, 0) + _sv.get("net_amount", 0)

    branch_breakdown = []
    for entry in sorted(branch_breakdown_map.values(), key=lambda x: x["sales_amount"], reverse=True):
        branch_breakdown.append({
            "branch": entry["branch"],
            "bills": entry["bills"],
            "salespeople_count": len(entry["salespeople"]),
            "gross_wt": round(entry["gross_wt"], 3),
            "sales_amount": round(entry["sales_amount"], 2),
            "net_amount": round(entry["net_amount"], 2),
            "profit": round(entry["profit"], 2),
            "studded_value": round(branch_studded_value_map.get(entry["branch"], 0), 2),
            "silver_profit": round(entry.get("silver_profit", 0), 2),
            "silver_wt": round(entry.get("silver_wt", 0), 3),
        })

    # Branch-wise Gold Purity Breakdown
    branch_gold_purity = {}
    for item in facets.get("branch_gold_purity", []):
        br = normalize_branch(item["_id"]["branch"])
        purity = item["_id"]["purity"] or "OTHER"
        if br not in branch_gold_purity:
            branch_gold_purity[br] = {}
        _bmaking = round(item.get("collected_making", 0) - item.get("making_cost", 0), 2)
        _bstone = round(item.get("stone_collected", 0) - item.get("stone_cost", 0), 2)
        _bnet = item.get("net_amount", 0)
        _bdisc = round(item.get("discount", 0), 2)
        branch_gold_purity[br][purity] = {
            "net_amount": round(_bnet, 2),
            "gross_wt": round(item.get("gross_wt", 0), 3),
            "bills": len(item.get("invoices", [])),
            "making_profit": _bmaking,
            "stone_profit": _bstone,
            "total_profit": round(_bmaking + _bstone, 2),
            "discount": _bdisc,
            "making_profit_pct": round(_bmaking / _bnet * 100, 2) if _bnet > 0 else 0,
            "gp_pct": round((_bmaking + _bstone) / _bnet * 100, 2) if _bnet > 0 else 0,
            "discount_pct": round(_bdisc / _bnet * 100, 2) if _bnet > 0 else 0,
        }
        branch_gold_purity[br][purity]["gp_tier"] = _gp_tier_for(purity, branch_gold_purity[br][purity]["gp_pct"]) if _bnet > 0 else None

    # Branch-wise Studded Article Breakdown
    branch_studded_articles = {}
    for item in facets.get("branch_studded_articles", []):
        br = normalize_branch(item["_id"]["branch"])
        art = item["_id"]["article_type"]
        label = ARTICLE_LABELS.get(art, art)
        if br not in branch_studded_articles:
            branch_studded_articles[br] = {}
        branch_studded_articles[br][label] = {
            "net_amount": round(item.get("net_amount", 0), 2),
            "gross_wt": round(item.get("gross_wt", 0), 3),
            "bills": len(item.get("invoices", [])),
            "profit": round(item.get("profit", 0), 2),
        }

    # Salesperson rankings — per-person GP = shared salesman-incentive GP (pt.356)
    sp_map = {}
    for s in facets.get("by_sp", []):
        sp = s["_id"]["sp"]
        br = normalize_branch(s["_id"]["branch"])
        if sp not in sp_map:
            sp_map[sp] = {"sales_person": sp, "branch": br, "total_sales": 0, "total_profit": 0, "total_gross_wt": 0, "total_bills": 0, "silver_wt": 0, "_by_branch": {}}
        sp_map[sp]["total_sales"] += s["sales_amount"]
        sp_map[sp]["total_profit"] += s.get("inc_profit", 0) or 0
        sp_map[sp]["total_gross_wt"] += s["gross_wt"]
        sp_map[sp]["silver_wt"] += s.get("silver_wt", 0) or 0
        _sp_bills = len(s.get("invoices", []))
        sp_map[sp]["total_bills"] += _sp_bills
        # v213.232 — per-till-branch tally (bills + sales) so the PDF can show a
        # cross-branch "also rang N bills at X" note for transferred sellers.
        _bbt = sp_map[sp]["_by_branch"].setdefault(br, {"bills": 0, "amount": 0.0})
        _bbt["bills"] += _sp_bills
        _bbt["amount"] += s.get("sales_amount", 0) or 0

    # Rank by GP (total_profit) descending — see /performance for rationale.
    # Ties broken by sales so the order is deterministic.
    salespeople = sorted(
        sp_map.values(),
        key=lambda x: (x.get("total_profit", 0), x.get("total_sales", 0)),
        reverse=True,
    )
    for i, sp in enumerate(salespeople):
        sp["rank"] = i + 1
        sp["total_sales"] = round(sp["total_sales"], 2)
        sp["total_profit"] = round(sp["total_profit"], 2)
        sp["total_gross_wt"] = round(sp["total_gross_wt"], 3)
        sp["silver_wt"] = round(sp.get("silver_wt", 0), 3)

    # v213.232 — attribute each salesperson row to their CURRENT Employee-Management
    # home branch (users.branch_id) — the same source of truth Performance Review
    # uses — so the Sales Report PDF (Employee Rankings, nightly + on-demand) never
    # shows a transferred seller under a stale till branch. The by_sp facet groups
    # per (salesperson, till-branch), so a multi-branch seller (e.g. RAMSAD, who
    # transferred HAMDAN->MUSAFFAH) would otherwise be labelled with whichever till
    # branch MongoDB returned first. Falls back to the till branch for sales-only
    # names with no employee/alias record.
    _sp_home_map = await build_branch_override_map(db)
    _sp_home_norm = {" ".join(k.split()): v for k, v in _sp_home_map.items()}
    # v-2026-08-04 — clamp each row's displayed branch to the caller's scope so a
    # director/manager never sees a (transferred) seller relabelled under another
    # store's name on the leaderboard.
    _allowed_norm_dash = {normalize_branch(b) for b in allowed_branches} if allowed_branches is not None else None
    for sp in salespeople:
        _raw_nm = (sp.get("sales_person") or "").strip().upper()
        _hb = _sp_home_map.get(_raw_nm) or _sp_home_norm.get(" ".join(_raw_nm.split()))
        _bb = sp.pop("_by_branch", {}) or {}
        if _hb:
            sp["branch"] = normalize_branch(_hb)
            # v213.232 — cross-branch ("transfer") activity: bills this seller rang
            # at a till OTHER than their current home branch during this period.
            # Only emitted for KNOWN employees; stays empty when there is no
            # cross-branch activity (a clean month) so the PDF/UI shows nothing.
            _home = sp["branch"]
            _cross = [
                {"branch": _b, "bills": _v.get("bills", 0), "amount": round(_v.get("amount", 0), 2)}
                for _b, _v in _bb.items()
                if _b and _b != _home and _v.get("bills", 0) > 0
            ]
            _cross.sort(key=lambda x: (-x["bills"], -x["amount"]))
            sp["cross_branch"] = _cross
        else:
            sp["cross_branch"] = []
        if _allowed_norm_dash is not None and normalize_branch(sp.get("branch") or "") not in _allowed_norm_dash:
            _in = next((b for b in _bb.keys() if normalize_branch(b) in _allowed_norm_dash), None)
            sp["branch"] = normalize_branch(_in) if _in else (sorted(_allowed_norm_dash)[0] if _allowed_norm_dash else sp.get("branch"))

    # Find current user's data
    my_data = None
    for sp in salespeople:
        if sp["sales_person"] == user_name or user_name in sp["sales_person"] or sp["sales_person"] in user_name:
            my_data = sp
            break

    # Attach target + incentive for the logged-in user.
    # We only compute for the current user (not the whole salespeople list)
    # to keep this endpoint snappy — employees never need the full list anyway.
    if my_data:
        # Resolve the month used for the target lookup. Always prefer the
        # explicit `month` arg; fall back to today's month for yearly/custom
        # views so the most recent monthly target is shown rather than nothing.
        target_month = month or now.month
        target_year = year
        # BUG FIX (v206 — 15/05/2026): include branch in the target lookup
        # so an orphan stub row in a DIFFERENT branch (e.g. a stale KARAMA
        # row left over from a transfer) doesn't shadow the real target row
        # in the user's current branch. Also prefer the row with non-zero
        # gp_target_amount when multiple exist (defensive against legacy
        # duplicate rows from the pre-v206 upload bug).
        sales_target, gp_target = await resolve_card_target(my_data["sales_person"], target_year, target_month, employee_id)

        # Per-article aggregation scoped to the user (needed for incentive math).
        my_match = {**match_filter, "sales_person": my_data["sales_person"]}
        art_rows = await db[SALES_COL].aggregate([
            {"$match": my_match},
            {"$addFields": {"_row_gp": _inc_gp_expr}},
            {"$group": {
                "_id": "$article_type",
                "gross_wt": {"$sum": "$gross_wt"},
                "sales_amount": {"$sum": "$sales_amount"},
                "collected_making": {"$sum": "$collected_making"},
                "gp": {"$sum": "$_row_gp"},
                "pieces": {"$sum": {"$ifNull": ["$pcs", 0]}},
            }},
        ]).to_list(None)
        sd, _mix = card_sales_data(art_rows, my_data.get("total_bills", 0))
        gold_sales_val, gold_wt_val, gold_profit_val = _mix["gold_sales"], _mix["gold_wt"], _mix["gold_profit"]
        diamond_sales_val, diamond_wt_val, diamond_profit_val = _mix["diamond_sales"], _mix["diamond_wt"], _mix["diamond_profit"]

        achievement_pct = (my_data["total_sales"] / sales_target * 100) if sales_target > 0 else 0
        gp_achievement_pct = (my_data["total_profit"] / gp_target * 100) if gp_target > 0 else 0
        # Load the FULL incentive setting (includes top-level policy fields
        # like eligibility threshold, pool split). calc_incentive falls back
        # to legacy math when the new fields are absent.
        setting = await get_incentive_setting()
        slabs = setting.get("target_slabs") or DEFAULT_TARGET_SLABS
        # When the user is on a GP-driven target (no sales target set), use
        # GP achievement to pick the slab so the forecast/incentive math
        # stays meaningful. Otherwise stick with the historical sales-based
        # achievement.
        slab_match_pct = achievement_pct if sales_target > 0 else gp_achievement_pct
        incentive = calc_incentive(slab_match_pct, sd, setting)

        # Forecast the next slab — what does the user need to push to the
        # next higher tier? This powers the "Incentive Forecast" nudge on
        # the Sales tab. If they're already at the top tier, `next_slab` is
        # None and the widget hides.
        next_slab = None
        gp_needed_for_next = None
        sales_needed_for_next = None
        forecast_basis = None  # "sales" | "gp" — drives the nudge phrasing
        active_target = sales_target if sales_target > 0 else gp_target
        active_actual = my_data["total_sales"] if sales_target > 0 else my_data["total_profit"]
        if active_target > 0 and active_actual is not None:
            forecast_basis = "sales" if sales_target > 0 else "gp"
            upcoming = [
                s for s in slabs
                if (s.get("min_achievement") or 0) > slab_match_pct
            ]
            if upcoming:
                next_slab = min(upcoming, key=lambda s: s.get("min_achievement") or 0)
                # Guard: a "next" slab is only useful if it actually offers a
                # better gold rate than what the user is on right now. This
                # prevents degenerate suggestions like "to unlock 0.15 AED/gm"
                # for a user already on 0.15 AED/gm (happens with negative
                # achievement that falls back to the lowest slab).
                current_rate = (
                    incentive.get("slab_applied", {}).get("gold_per_gm")
                    or incentive.get("slab_applied", {}).get("gold_fills_per_gm")
                    or 0
                )
                next_rate = next_slab.get("gold_per_gm") or next_slab.get("gold_fills_per_gm") or 0
                if next_rate <= current_rate:
                    next_slab = None
                else:
                    target_pct = next_slab.get("min_achievement") or 0
                    # How much MORE of the active metric is required.
                    needed = max(0.0, (target_pct / 100.0) * active_target - active_actual)
                    if forecast_basis == "sales":
                        sales_needed_for_next = round(needed, 2)
                        # Approximate GP uplift using the user's running GP ratio.
                        if my_data["total_sales"] > 0 and my_data["total_profit"] is not None:
                            gp_ratio = my_data["total_profit"] / my_data["total_sales"]
                            gp_needed_for_next = round(max(0.0, needed * gp_ratio), 2)
                    else:
                        gp_needed_for_next = round(needed, 2)
                        # Approximate sales uplift using running GP ratio.
                        if my_data["total_profit"] not in (None, 0) and my_data["total_sales"] > 0:
                            gp_ratio = my_data["total_profit"] / my_data["total_sales"]
                            if gp_ratio > 0:
                                sales_needed_for_next = round(max(0.0, needed / gp_ratio), 2)

        my_data["target_amount"] = round(sales_target, 2)
        my_data["gp_target_amount"] = round(gp_target, 2)
        my_data["achievement_pct"] = round(achievement_pct, 1)
        my_data["gp_achievement_pct"] = round(gp_achievement_pct, 1)
        my_data["target_month"] = target_month
        my_data["target_year"] = target_year
        my_data["incentive"] = incentive
        my_data["next_slab"] = next_slab
        my_data["sales_needed_for_next_slab"] = sales_needed_for_next
        my_data["gp_needed_for_next_slab"] = gp_needed_for_next
        my_data["forecast_basis"] = forecast_basis
        # Product-mix breakdown (Gold = GJW+GCGB, Diamond = DJW+PTJW). Surfaces
        # on the Incentives tab so the user can reconcile against Excel
        # without confusing total-vs-gold weight numbers.
        my_data["gold_sales"] = round(gold_sales_val, 2)
        my_data["gold_gross_wt"] = round(gold_wt_val, 3)
        my_data["gold_profit"] = round(gold_profit_val, 2)
        my_data["diamond_sales"] = round(diamond_sales_val, 2)
        my_data["diamond_gross_wt"] = round(diamond_wt_val, 3)
        my_data["diamond_profit"] = round(diamond_profit_val, 2)
        # pt.358 — bills the implausible-GP guard is holding back (shown as "under review" on the card)
        from helpers.gp_flags import under_review_by_salesperson, under_review_for
        my_data["bills_under_review"] = under_review_for(
            await under_review_by_salesperson(date_from, date_to, [my_data["sales_person"]]), my_data["sales_person"])

    # Last data date
    last_date_doc = await db[SALES_COL].find_one(
        {"date": {"$ne": None}}, {"_id": 0, "date": 1}, sort=[("date", -1)]
    )
    last_data_date = last_date_doc["date"] if last_date_doc else None

    # Available article types for filter (exclude OTHER)
    all_articles = await db[SALES_COL].distinct("article_type")
    available_articles = [{"key": a, "label": ARTICLE_LABELS.get(a, a)} for a in sorted(all_articles) if a and a not in HIDDEN_ARTICLES]

    # Available branches for filter — branches with actual data in the
    # current period PLUS every active branch master (so newly-created
    # branches surface in the dropdown immediately, even before the first
    # Excel upload).
    avail_match = {"date": {"$gte": date_from, "$lte": date_to}}
    if allowed_branches is not None:
        if len(allowed_branches) == 1:
            avail_match["branch"] = allowed_branches[0]
        elif len(allowed_branches) > 1:
            avail_match["branch"] = {"$in": allowed_branches}
    avail_branches_raw = await db[SALES_COL].distinct("branch", avail_match)
    branches_with_data = set()
    for b in avail_branches_raw:
        if b:
            branches_with_data.add(normalize_branch(b))

    # v213.69 — Also surface every active configured branch master.
    # Without this, new branches like "SILVER-MUSSAFAH" never appear in
    # Sales Turnover filters until somebody uploads invoices for them.
    masters_branches = await db["masters"].find(
        {
            "master_type": "branch",
            "$or": [
                {"metadata.is_active": {"$exists": False}},
                {"metadata.is_active": True},
            ],
        },
        {"_id": 0, "value": 1, "metadata": 1},
    ).to_list(500)
    for m in masters_branches:
        # Prefer the canonical-cased `value` (e.g. "SILVER-MUSSAFAH"),
        # fall back to the legacy `metadata.branch_id` when value missing.
        label = m.get("value") or (m.get("metadata") or {}).get("branch_id") or ""
        if label:
            branches_with_data.add(normalize_branch(label))

    # v213.70 — Final pass: strip inactive branches even if their historical
    # invoices are still in the collection. Branches admin = source of truth.
    _inactive = await get_inactive_branch_aliases()
    if _inactive:
        inactive_norm = {normalize_branch(b) for b in _inactive}
        branches_with_data = {b for b in branches_with_data if b not in inactive_norm}

    available_branches = sorted(branches_with_data)

    # v213.119 — Scope the branch PICKER to the user's allowed branches.
    # Data is already branch-scoped via effective_branches, but the filter list
    # itself was leaking every company branch to directors/managers. They must
    # only SEE their permitted branches. Management roles (allowed_branches None)
    # still see all.
    if allowed_branches is not None:
        _allowed_norm = {normalize_branch(b) for b in allowed_branches}
        available_branches = [b for b in available_branches if normalize_branch(b) in _allowed_norm]
    if role in MANAGEMENT_ROLES:
        access = "full"
    elif role in DIRECTOR_ROLES:
        access = "director"
    else:
        # pt.403 — explicit branch assignments / view-all give a non-director the multi-store ("director") view
        _, access = granted_scope(role, branch_id, assigned_branches, bool(user.get("can_view_all_branches")))

    _v2_payload = {
        "access": access,
        "role": role,
        "user_name": user_name,
        "period": period,
        "year": year,
        "month": month,
        "date_from": date_from,
        "date_to": date_to,
        "last_data_date": last_data_date,
        "kpi": kpi,
        "article_breakdown": article_breakdown,
        "branch_breakdown": branch_breakdown,
        "branch_gold_purity": branch_gold_purity,
        "branch_studded_articles": branch_studded_articles,
        "salespeople": salespeople if access != "employee" else [],
        "my_data": my_data,
        "total_salespeople": len(salespeople),
        "available_articles": available_articles,
        "available_branches": available_branches,
    }
    _v2_now = _tva_time.time()
    # Bound the cache: prune expired entries, then hard-cap total size so many
    # distinct param combos over the TTL window can't bloat memory.
    if len(_V2_CACHE) > 200:
        for _ck in [k for k, v in _V2_CACHE.items() if _v2_now - v[0] > _V2_TTL and k not in _V2_WARM_KEYS]:
            _V2_CACHE.pop(_ck, None)
        if len(_V2_CACHE) > 200:
            _V2_CACHE.clear()
            _V2_WARM_KEYS.clear()
    _V2_CACHE[_v2_key] = (_v2_now, _v2_payload)
    return _v2_payload


# ============ LATEST DATA DATE ============

@router.get("/v2/latest-date")
async def get_latest_data_date():
    """Returns the most recent date in the sales_invoices collection."""
    last_date_doc = await db[SALES_COL].find_one(
        {"date": {"$ne": None}}, {"_id": 0, "date": 1}, sort=[("date", -1)]
    )
    last_data_date = last_date_doc["date"] if last_date_doc else None
    return {"last_data_date": last_data_date}


# ============ TREND DATA (Daily Sales) ============

@router.get("/v2/trend")
async def get_sales_trend(
    employee_id: str = Query(...),
    period: str = Query("custom"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
):
    """
    Returns daily aggregated sales data for charting.
    Response: { daily: [{date, amount}, ...] }
    """
    import calendar

    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "role": 1, "branch_id": 1, "assigned_branches": 1, "can_view_all_branches": 1, "portal_branches": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = (user.get("role") or "employee").lower()
    branch_id = (user.get("branch_id") or "").upper()
    assigned_branches = user.get("assigned_branches") or []

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from = from_date
        date_to = to_date
    elif period == "month" and month and month > 0:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    # Role-based branch visibility — pt.454: the one rule (`role_scope`), spellings by canonical identity
    allowed_branches = await role_scope(role, employee_id, branch_id, assigned_branches,
                                        bool(user.get("can_view_all_branches")), user.get("portal_branches"))
    if allowed_branches is not None:
        allowed_branches = expand_branch_spellings(allowed_branches, await db[SALES_COL].distinct("branch"))

    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to}
    }
    if allowed_branches is not None:
        if len(allowed_branches) == 1:
            match_filter["branch"] = allowed_branches[0]
        else:
            match_filter["branch"] = {"$in": allowed_branches}

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": "$date",
            "amount": {"$sum": "$sales_amount"},
        }},
        {"$sort": {"_id": 1}}
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
    daily = [{"date": r["_id"], "amount": round(r["amount"], 2)} for r in rows if r["_id"]]

    return {"daily": daily}


# ============ KARAT TREND (Gold GP % month-over-month) ============
# pt.304 — 6-month Gold GP % per karat (24K/22K/18K/14K) with colour tiers,
# store-scoped exactly like /v2/dashboard. Shared by the app block under
# "Gold Profit by Karat" and the PDF / Excel Sales Report.
_KT_CACHE: Dict[str, tuple] = {}
_KT_TTL = 120.0


def _karat_sort_key(purity: str):
    p = (purity or "").upper()
    return (-int(p[:-1]) if p.endswith("K") and p[:-1].isdigit() else 0, p)


def _month_window(anchor_y: int, anchor_m: int, n: int) -> list:
    months = []
    yy, mm = anchor_y, anchor_m
    for _ in range(n):
        months.append((yy, mm))
        mm -= 1
        if mm == 0:
            mm, yy = 12, yy - 1
    months.reverse()
    return months


async def build_karat_trend(employee_id: str, year: Optional[int] = None, month: Optional[int] = None,
                            to_date: Optional[str] = None, branch: Optional[str] = None,
                            article_type: Optional[str] = None, months: int = 6) -> dict:
    """Gold GP % (= (Making GP + Stone GP) / Net) per karat for the last `months`
    calendar months ending at the anchor month (to_date → year/month → latest data)."""
    import calendar
    from helpers.gold_gp_tiers import get_gold_gp_tiers
    months = max(2, min(int(months or 6), 12))
    key = repr((employee_id, year, month, to_date, branch, article_type, months))
    hit = _KT_CACHE.get(key)
    if hit and (_tva_time.time() - hit[0]) < _KT_TTL:
        return hit[1]

    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "role": 1, "branch_id": 1, "assigned_branches": 1, "portal_branches": 1, "can_view_all_branches": 1})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    role = (user.get("role") or "employee").lower()
    portal_branches = [(b or "").upper() for b in (user.get("portal_branches") or []) if b]
    _allowed, effective = await resolve_effective_branches(
        role, employee_id, (user.get("branch_id") or "").upper(),
        user.get("assigned_branches") or [], portal_branches, branch, bool(user.get("can_view_all_branches")))
    bm = await branch_match_clause(effective)
    if bm is None:
        return {"access": "none", "reason": "No access to selected branch", "months": [], "karats": []}

    last_dd_doc = await db[SALES_COL].find_one({"date": {"$ne": None}}, {"_id": 0, "date": 1}, sort=[("date", -1)])
    last_dd = (last_dd_doc or {}).get("date") or ""
    if to_date and len(to_date) >= 7:
        ay, am = int(to_date[:4]), int(to_date[5:7])
    elif month and year:
        ay, am = int(year), int(month)
    else:
        yr = int(year) if year else (int(last_dd[:4]) if last_dd else datetime.now(timezone.utc).year)
        in_year = await db[SALES_COL].find_one(
            {"date": {"$gte": f"{yr}-01-01", "$lte": f"{yr}-12-31"}}, {"_id": 0, "date": 1}, sort=[("date", -1)])
        ay, am = (yr, int(in_year["date"][5:7])) if in_year else (yr, 12)
    window = _month_window(ay, am, months)

    types = set(GOLD_WEIGHT_TYPES)
    if article_type:
        sel = {t.strip().upper() for t in article_type.split(",") if t.strip()}
        if sel & types:
            types = sel & types
    first_y, first_m = window[0]
    match = {
        "date": {"$gte": f"{first_y:04d}-{first_m:02d}-01",
                 "$lte": f"{ay:04d}-{am:02d}-{calendar.monthrange(ay, am)[1]:02d}"},
        "article_type": {"$in": sorted(types)},
        **bm,
    }
    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": {"m": {"$substr": ["$date", 0, 7]}, "p": {"$ifNull": ["$purity", ""]}},
            "net_amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
            "collected_making": {"$sum": {"$ifNull": ["$collected_making", 0]}},
            "making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}},
            "stone_collected": {"$sum": {"$ifNull": ["$stone_collected", 0]}},
            "stone_cost": {"$sum": {"$ifNull": ["$stone_cost", 0]}},
        }},
    ]
    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)

    by_karat: Dict[str, Dict[str, dict]] = {}
    for r in rows:
        purity = (r["_id"].get("p") or "").strip().upper()
        if not purity or purity == "OTHER":
            continue
        gp = (r.get("collected_making", 0) - r.get("making_cost", 0)) + (r.get("stone_collected", 0) - r.get("stone_cost", 0))
        by_karat.setdefault(purity, {})[r["_id"]["m"]] = {"net": r.get("net_amount", 0) or 0, "gp": gp}

    month_keys = [f"{yy:04d}-{mm:02d}" for yy, mm in window]
    anchor_key = month_keys[-1]
    anchor_partial = bool(last_dd) and last_dd[:7] == anchor_key and last_dd[:10] < f"{ay:04d}-{am:02d}-{calendar.monthrange(ay, am)[1]:02d}"
    months_out = []
    for (yy, mm), mk in zip(window, month_keys):
        label = f"{calendar.month_abbr[mm]} {str(yy)[2:]}"
        months_out.append({"key": mk, "label": label, "partial": mk == anchor_key and anchor_partial})

    karats = []
    for purity in sorted(by_karat, key=_karat_sort_key):
        pts = []
        for mk in month_keys:
            cell = by_karat[purity].get(mk)
            net = round((cell or {}).get("net", 0), 2)
            gp = round((cell or {}).get("gp", 0), 2)
            pct = round(gp / net * 100, 2) if net > 0 else None
            pts.append({"month": mk, "net": net, "gp": gp, "gp_pct": pct,
                        "tier": _gp_tier_for(purity, pct) if pct is not None else None})
        if not any(p["net"] > 0 for p in pts):
            continue
        latest, prev = pts[-1], pts[-2]
        delta = round(latest["gp_pct"] - prev["gp_pct"], 2) if latest["gp_pct"] is not None and prev["gp_pct"] is not None else None
        karats.append({"purity": purity, "points": pts, "latest_pct": latest["gp_pct"], "prev_pct": prev["gp_pct"], "delta_pct": delta})

    out = {
        "anchor": anchor_key,
        "anchor_partial": anchor_partial,
        "last_data_date": last_dd[:10] if last_dd else None,
        "months": months_out,
        "karats": karats,
        "tiers": get_gold_gp_tiers(),
        "article_types": sorted(types),
        "branches": sorted(set(effective)) if effective is not None else None,
    }
    _KT_CACHE[key] = (_tva_time.time(), out)
    return out


@router.get("/v2/karat-trend")
async def get_karat_trend(
    employee_id: str = Query(...),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD — anchor month (custom range end)"),
    branch: Optional[str] = Query(None),
    article_type: Optional[str] = Query(None),
    months: int = Query(6, ge=2, le=12),
):
    """pt.304 — month-over-month Gold GP % per karat (last N months ending at the selected month)."""
    return await build_karat_trend(employee_id, year, month, to_date, branch, article_type, months)


# ============ TARGETS VS ACTUALS ============

@router.get("/v2/targets")
@cached("sales", 300)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def get_targets_vs_actuals(
    employee_id: str = Query(...),
    year: int = Query(...),
    month: Optional[int] = Query(0),
    branch: Optional[str] = Query(None, description="Optional CSV of branch names to scope on top of role-based visibility"),
    period: Optional[str] = Query(None, description="'month' | 'year' | 'custom' — when 'custom' supply from_date+to_date"),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD — used when period=custom"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD — used when period=custom"),
):
    """
    Returns branch and salesperson targets vs actuals for comparison.
    Response: { items: [{type, name, target, actual, gp_target?, gp_actual}, ...] }

    Salesperson list excludes directors / managers / HO desk staff so the
    leaderboard only shows actual revenue-generating salespeople. Items are
    sorted highest achievement first (branches first, then salespeople), so
    directors can scan the ranking at a glance.

    Date scope resolution (matches `/v2/dashboard`):
      • period='custom' + from_date + to_date → that exact range.
        Targets are PRO-RATED by days-in-range / days-in-month so a
        single-day pick doesn't compare full-month targets against
        one-day actuals (the headline "200% over" bug).
      • month > 0 → that single month (full month range, no pro-rating).
      • month = 0 → full year.
    """
    import calendar
    from datetime import date as _date

    # TTL cache — serve identical repeat/concurrent requests instantly.
    _ck = f"{employee_id}|{year}|{month}|{branch}|{period}|{from_date}|{to_date}"  # date-fmt-ok: internal TTL cache key, never displayed
    _now = _tva_time.time()
    _hit = _TVA_CACHE.get(_ck)
    if _hit and (_now - _hit[0]) < _TVA_TTL:
        return _hit[1]

    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "role": 1, "branch_id": 1, "assigned_branches": 1, "can_view_all_branches": 1, "portal_branches": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = (user.get("role") or "employee").lower()
    branch_id = (user.get("branch_id") or "").upper()
    assigned_branches = user.get("assigned_branches") or []

    # --- Date range + pro-ration factor ---------------------------------
    # `target_proration` scales each monthly target so a partial range
    # (e.g., one day) compares against an equivalent slice of the target.
    # 1.0 = full month/year, 0.032 = 1 of 31 days, etc.
    is_custom = (period or "").lower() == "custom" and from_date and to_date
    target_proration: float = 1.0
    target_month_for_lookup: Optional[int] = None  # which month's target row to load
    ytd_filter_max_month: Optional[int] = None     # year-mode only: cap target months at YTD

    if is_custom:
        date_from = str(from_date)[:10]
        date_to = str(to_date)[:10]
        # Parse range
        try:
            d1 = _date.fromisoformat(date_from)
            d2 = _date.fromisoformat(date_to)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid from_date / to_date format. Expected YYYY-MM-DD.")
        if d2 < d1:
            d1, d2 = d2, d1
            date_from, date_to = date_to, date_from
        days_in_range = (d2 - d1).days + 1
        # Only pro-rate when the range fits inside a single month — otherwise
        # we don't have a clean denominator. Cross-month ranges fall back to
        # full-month targets (the legacy behavior; rare in practice since
        # the UI's date picker is normally same-month).
        if d1.year == d2.year and d1.month == d2.month:
            target_month_for_lookup = d1.month
            year = d1.year  # ensure target lookup uses the actual month-year
            days_in_month = calendar.monthrange(d1.year, d1.month)[1]
            target_proration = days_in_range / days_in_month
        else:
            target_month_for_lookup = None  # use full-year target sum
    elif month and month > 0:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
        target_month_for_lookup = month
        target_proration = 1.0
    else:
        # Year mode → YTD (Jan 1 → today) for the current year, full year for
        # past years. The user explicitly asked for this behaviour:
        # "If I click year it should show TILL DATE target achievement."
        # We also scope the target lookup to months 1..current_month so a
        # year-view doesn't compare YTD actuals against full-year targets
        # (which would show 50% even if every month was on track).
        date_from = f"{year}-01-01"
        today = _date.today()
        if today.year == year:
            date_to = today.isoformat()
            ytd_month = today.month
            target_month_for_lookup = None  # sum months 1..ytd_month below
            ytd_filter_max_month = ytd_month
        elif year < today.year:
            date_to = f"{year}-12-31"
            target_month_for_lookup = None
            ytd_filter_max_month = 12
        else:
            # future year — no actuals, just show all uploaded targets
            date_to = f"{year}-12-31"
            target_month_for_lookup = None
            ytd_filter_max_month = 12
        target_proration = 1.0

    # Role-based branch visibility — produce list of normalized variants. pt.454: the one rule (`role_scope`).
    from helpers.branch_scope import normalize_branch as _nb
    allowed_branches = await role_scope(role, employee_id, branch_id, assigned_branches,
                                        bool(user.get("can_view_all_branches")), user.get("portal_branches"))
    if allowed_branches is not None:
        variants: set = set()
        for b in allowed_branches:
            n = _nb(b)
            variants.update({str(b).upper(), n, f"AL {n}"})
            variants.update(str(v).upper() for v in get_all_variants(n))
        allowed_branches = sorted(variants)

    # UI branch filter — narrows the role-based set further. Skip when the
    # caller picks "all" / empty / no filter.
    ui_branches = None
    if branch and branch.strip().lower() not in ("", "all"):
        wanted: set = set()
        for raw in str(branch).split(","):
            raw = raw.strip()
            if not raw:
                continue
            u = raw.upper()
            wanted.add(u)
            wanted.add(_nb(raw))
            wanted.add(f"AL {_nb(raw)}")
        ui_branches = sorted(wanted)
        if allowed_branches is not None:
            # Intersect with the role-allowed set so a user can never widen
            # their scope by passing extra branches in the query.
            allowed_lower = {b.upper() for b in allowed_branches}
            ui_branches = [b for b in ui_branches if b.upper() in allowed_lower]
        allowed_branches = ui_branches if ui_branches else allowed_branches

    items = []

    # --- Branch Targets ---
    # Read from `branch_monthly_targets` (populated by the Excel uploader).
    # Fall back to legacy `branch_sales_targets` if no targets are found.
    branch_targets = {}
    target_query_new = {"year": year, "metric": "sales", "category": {"$ne": "__rollup__"}}
    if target_month_for_lookup and target_month_for_lookup > 0:
        target_query_new["month"] = target_month_for_lookup
    elif ytd_filter_max_month and ytd_filter_max_month < 12:
        # Year mode for the current year — only sum targets for months 1..today.month
        # so we compare YTD targets against YTD actuals (not full-year targets).
        target_query_new["month"] = {"$lte": ytd_filter_max_month}
    async for t in db["branch_monthly_targets"].find(target_query_new, {"_id": 0}):
        # branch is lowercase in the new collection
        br = (t.get("branch") or "").upper()
        if allowed_branches is not None and br not in [b.upper() for b in allowed_branches]:
            continue
        branch_targets[br] = branch_targets.get(br, 0) + float(t.get("amount") or 0)

    # Legacy fallback (manual UI-set targets)
    if not branch_targets:
        legacy_query = {"year": year}
        if target_month_for_lookup and target_month_for_lookup > 0:
            legacy_query["month"] = target_month_for_lookup
        elif ytd_filter_max_month and ytd_filter_max_month < 12:
            legacy_query["month"] = {"$lte": ytd_filter_max_month}
        if allowed_branches is not None:
            legacy_query["branch"] = {"$in": allowed_branches}
        async for t in db[TARGETS_COL].find(legacy_query, {"_id": 0}):
            br = (t.get("branch") or "").upper()
            branch_targets[br] = branch_targets.get(br, 0) + t.get("target_amount", 0)

    # Apply target pro-ration so partial-range comparisons are honest
    # (single-day pick vs monthly target = 200% over otherwise).
    # v212.8 (18/05/2026): keep the un-prorated branch totals too so the
    # mobile UI can show "Target for selected days · Monthly total".
    branch_targets_full = dict(branch_targets)
    if target_proration != 1.0:
        branch_targets = {k: v * target_proration for k, v in branch_targets.items()}
    # pt.389 — store GP targets too (Nishka Target Card "gp" metric) so the Silver counter
    # (and every store) card can show Sales AND GP target on the mobile dashboard.
    branch_gp_targets: Dict[str, float] = {}
    async for t in db["branch_monthly_targets"].find({**target_query_new, "metric": "gp"}, {"_id": 0}):
        br = (t.get("branch") or "").upper()
        if allowed_branches is not None and br not in [b.upper() for b in allowed_branches]:
            continue
        branch_gp_targets[br] = branch_gp_targets.get(br, 0) + float(t.get("amount") or 0)
    branch_gp_targets_full = dict(branch_gp_targets)
    if target_proration != 1.0:
        branch_gp_targets = {k: v * target_proration for k, v in branch_gp_targets.items()}

    # Get actuals per branch
    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to}
    }
    if allowed_branches is not None:
        match_filter["branch"] = {"$in": allowed_branches}

    # Pull both Sales AND GP actuals in a single pipeline so the frontend can
    # render the appropriate comparison (sales-vs-sales or gp-vs-gp) based on
    # which target is set. GP uses the same SAFE_GP_EXPR formula as every other
    # endpoint so numbers reconcile across dashboards.
    # v213.168 — attribute actuals by the salesperson's HOME (Employee-Management)
    # branch, the single source of truth, so transfers re-attribute instantly.
    # pt.300 — every bill rung at the store counts (no excluded-seller drop).
    _home_override = await build_branch_override_map(db)
    _home_stages = branch_attr_stages(_home_override, exclude_upper=None)
    branch_actuals_pipeline = [
        {"$match": match_filter},
        *_home_stages,
        {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
        {"$group": {
            "_id": "$branch",
            "actual": {"$sum": "$sales_amount"},
            "gp_actual": {"$sum": "$_row_gp"},
        }}
    ]
    branch_actual_rows = await db[SALES_COL].aggregate(branch_actuals_pipeline).to_list(None)
    branch_actuals = {r["_id"]: round(r["actual"], 2) for r in branch_actual_rows if r["_id"]}
    branch_gp_actuals = {r["_id"]: round(r.get("gp_actual", 0) or 0, 2) for r in branch_actual_rows if r["_id"]}

    # Build a name-based exclusion set: any user whose role is
    # director/manager/management OR whose branch_id is HO is NOT a
    # salesperson and should be hidden from the salesperson rows. We match by
    # canonical UPPER name (the same key sales_invoices.sales_person uses).
    # v213.144 — Use the CANONICAL `_is_sales_target_eligible` filter (the SAME
    # one `/performance` and `/targets/unassigned-salespeople` already use) so
    # the Target-vs-Actual list and the Set-Targets grid AGREE on who is a
    # salesperson. The previous ad-hoc exclusion was simultaneously:
    #   • too broad — it dropped EVERY user whose role == "manager", hiding
    #     selling deputy managers like YAKOOB KOPPAN (DEPUTY MANAGER-SALES),
    #   • and buggy — `"COO" in designation` substring-matched "MARKETING
    #     COORDINATOR" (→ "COORDINATOR"), wrongly hiding JOCELYN DISO GULENG.
    # Both showed in /performance (which uses the canonical filter) but their
    # saved GP target never loaded here, so the grid looked blank and a manual
    # save appeared to "not save" (the value reloaded empty). Eligibility is
    # driven by department/section/designation containing "SALES", minus
    # Store Directors, HO staff and resigned/deactivated employees.
    exclude_names: set = set()
    async for u in db["users"].find(
        {},
        {"_id": 0, "name": 1, "role": 1, "branch_id": 1, "branch": 1,
         "designation": 1, "department": 1, "section": 1, "is_active": 1,
         "always_include_in_targets": 1, "exclude_from_targets": 1},
    ):
        nm = (u.get("name") or "").strip().upper()
        if nm and not _is_sales_target_eligible(u):
            exclude_names.add(nm)

    # --- Salesperson Targets ---
    emp_target_query = {"year": year}
    if target_month_for_lookup and target_month_for_lookup > 0:
        emp_target_query["month"] = target_month_for_lookup
    elif ytd_filter_max_month and ytd_filter_max_month < 12:
        # Year mode for the current year — cap target sum at YTD month so
        # we don't compare YTD actuals against full-year targets.
        emp_target_query["month"] = {"$lte": ytd_filter_max_month}
    if allowed_branches is not None:
        emp_target_query["branch"] = {"$in": allowed_branches}

    emp_targets: Dict[str, float] = {}
    emp_gp_targets: Dict[str, float] = {}
    # Track which months each person has a target for. In year mode we use
    # this to scope their actuals to only those months, so a salesperson
    # who only has a May target doesn't appear as "200% over" when YTD
    # actuals include Jan-May. Apples to apples.
    #
    # We track SALES-target months and GP-target months SEPARATELY because
    # the same salesperson can have (a) GP-only target in April, (b) Sales
    # target in May. Without separation, year mode would compare April+May
    # GP actual against May sales target — meaningless.
    emp_sales_target_months: Dict[str, set] = {}
    emp_gp_target_months: Dict[str, set] = {}
    branch_target_months: Dict[str, set] = {}
    # Branch each salesperson belongs to (from their uploaded target row) so the
    # UI can group the Person list branch-wise. (v213.101)
    emp_branch: Dict[str, str] = {}
    # Provenance — answers "where is this target coming from?" The user
    # explicitly asked: "I want to know from where the target is getting
    # calculated." We surface the LATEST upload's assigned_by + updated_at
    # per salesperson so the UI can show "uploaded 12/05/2026 by superadmin".
    emp_latest_assigned_by: Dict[str, str] = {}
    emp_latest_updated_at: Dict[str, str] = {}
    emp_scheme_targets: Dict[str, float] = {}  # pt.389
    emp_eid: Dict[str, str] = {}
    # pt.405 — ONE row per seller. The uploaded target row carries the HR spelling ("VASIL K", "BIPIN BABU",
    # "ABDELGALIL NEMR ABDELNAEIM ABDELGALIL") while invoices carry the sales spelling ("VASIL", "BIBIN BABU",
    # "ABDELGALIL NEMR"); keyed by raw name they produced a target-only row AND an actual-only row for the same code.
    # Resolve every name to its employee code up-front and fold aliases into one canonical name (the invoice spelling
    # with the most sales, else the target name) BEFORE targets / actuals are summed.
    _raw_targets = [t async for t in db[EMP_TARGETS_COL].find(emp_target_query, {"_id": 0})]
    _inv_branch_rows = await db[SALES_COL].aggregate([
        {"$match": match_filter},
        {"$group": {"_id": {"sp": "$sales_person", "br": "$branch"}, "amt": {"$sum": "$sales_amount"}}},
    ]).to_list(None)
    _sp_branch_amts: Dict[str, Dict[str, float]] = {}
    for _r in _inv_branch_rows:
        _spn = _r["_id"].get("sp")
        _brn = (_r["_id"].get("br") or "").upper()
        if not _spn or not _brn:
            continue
        _bucket = _sp_branch_amts.setdefault(_spn, {})
        _bucket[_brn] = _bucket.get(_brn, 0) + (_r.get("amt") or 0)
    _inv_total = {n: sum(m.values()) for n, m in _sp_branch_amts.items()}
    _target_names = {t["employee_name"] for t in _raw_targets if t.get("employee_name")}
    _all_names = _target_names | set(_inv_total.keys())
    name_to_code: Dict[str, str] = {}
    name_to_branch: Dict[str, str] = {}
    if _all_names:
        from helpers.salesperson_match import resolve_salesperson_codes
        _resolved = await resolve_salesperson_codes(db, list(_all_names))
        for _sp, _info in _resolved.items():
            if _info.get("code"):
                name_to_code[_sp] = _info["code"]
            if _info.get("branch_id"):
                name_to_branch[_sp] = str(_info["branch_id"]).upper()
    _by_code: Dict[str, list] = {}
    for _n in _all_names:
        if name_to_code.get(_n):
            _by_code.setdefault(name_to_code[_n], []).append(_n)
    _canon: Dict[str, str] = {}
    for _names in _by_code.values():
        if len(_names) > 1:
            _primary = max(_names, key=lambda n: (_inv_total.get(n, 0), n in _target_names, n))
            for _n in _names:
                _canon[_n] = _primary
    _cn = lambda n: _canon.get(n, n)  # noqa: E731
    _alias_names: Dict[str, list] = {}
    for _n, _p in _canon.items():
        _alias_names.setdefault(_p, []).append(_n)
    # Option (b) — credit a salesperson to the PHYSICAL STORE where they billed (dominant invoice branch by value);
    # falls back to target/home branch only when they have no sales in the period.
    sp_invoice_branch: Dict[str, str] = {}
    _canon_branch_amts: Dict[str, Dict[str, float]] = {}
    for _spn, _brmap in _sp_branch_amts.items():
        _b = _canon_branch_amts.setdefault(_cn(_spn), {})
        for _brn, _amt in _brmap.items():
            _b[_brn] = _b.get(_brn, 0) + _amt
    for _spn, _brmap in _canon_branch_amts.items():
        sp_invoice_branch[_spn] = max(_brmap.items(), key=lambda kv: kv[1])[0]
    # v213.147 — Collapse duplicate target rows per (salesperson, month).
    # A salesperson has exactly ONE target per month; `branch` is only an
    # attribute of that row (the store they were in). When a salesperson
    # changes branch, a stale row under the OLD branch lingers (the unique
    # key is name+branch+month+year). Previously this loop SUMMED both rows,
    # inflating the displayed GP target (e.g. HR saved 36,200 but the screen
    # showed 41,200 = 36,200 + a stale 5,000 KARAMA row). Keep only the
    # most-recently-updated row for each (name, month), then sum across months
    # (year mode) — never across duplicate branch rows of the same month.
    _best_row: Dict[tuple, dict] = {}
    for t in _raw_targets:
        sp = _cn(t["employee_name"])
        m = t.get("month")
        k = (sp, int(m) if m else 0)
        ua_cmp = str(t.get("updated_at") or "").replace(" ", "T")[:26]
        prev = _best_row.get(k)
        if prev is None or ua_cmp >= str(prev.get("updated_at") or "").replace(" ", "T")[:26]:
            _best_row[k] = t

    for (sp, m_int), t in _best_row.items():
        if t.get("branch"):
            emp_branch.setdefault(sp, str(t["branch"]).upper())
        st_amt = (t.get("target_amount") or 0)
        gp_amt = (t.get("gp_target_amount") or 0)
        sc_amt = (t.get("scheme_target_amount") or 0)  # pt.389 — Scheme AED target (pt.380) rides along, pro-rated the same way
        if sc_amt:
            emp_scheme_targets[sp] = emp_scheme_targets.get(sp, 0) + float(sc_amt)
            if t.get("employee_id"):
                emp_eid.setdefault(sp, str(t["employee_id"]))
        if st_amt:
            emp_targets[sp] = emp_targets.get(sp, 0) + st_amt
        if gp_amt:
            emp_gp_targets[sp] = emp_gp_targets.get(sp, 0) + gp_amt
        if m_int:
            if st_amt:
                emp_sales_target_months.setdefault(sp, set()).add(m_int)
            if gp_amt:
                emp_gp_target_months.setdefault(sp, set()).add(m_int)
            br = (t.get("branch") or "").upper()
            if br and (st_amt or gp_amt):
                branch_target_months.setdefault(br, set()).add(m_int)
        # Provenance: keep the most recent upload timestamp per person.
        # `updated_at` may be a datetime (newer records) or an ISO string
        # (legacy) — coerce to string for safe string-comparison.
        ua_raw = t.get("updated_at")
        ua = str(ua_raw)[:25] if ua_raw else ""
        if ua:
            existing_ua = emp_latest_updated_at.get(sp)
            if (not existing_ua) or (ua > existing_ua):
                emp_latest_updated_at[sp] = ua
                emp_latest_assigned_by[sp] = t.get("assigned_by") or ""

    # Pro-rate salesperson targets for partial ranges.
    # v212.8 (18/05/2026): keep the un-prorated "full month" values too so
    # the mobile UI can display BOTH numbers ("Target: AED 16,300 for 4
    # days · Monthly: AED 112,100"). Pre-fix the user complained that the
    # mobile-displayed target didn't match what was uploaded — the upload
    # was the monthly figure but the UI only showed the prorated slice
    # with no indication it had been scaled.
    emp_targets_full = dict(emp_targets)
    emp_gp_targets_full = dict(emp_gp_targets)
    emp_scheme_targets_full = dict(emp_scheme_targets)
    if target_proration != 1.0:
        emp_targets = {k: v * target_proration for k, v in emp_targets.items()}
        emp_gp_targets = {k: v * target_proration for k, v in emp_gp_targets.items()}
        emp_scheme_targets = {k: v * target_proration for k, v in emp_scheme_targets.items()}

    # pt.389 — new-scheme AED actually done in the same date window (Σ Inst. Amt. of counted enrolments; Pending /
    # Fund Withdraw / Fund Transfer excluded exactly like the Scheme Targets module).
    from helpers.salesperson_match import normalize_person_name as _normalize_person_name
    try:
        from routes.scheme_targets import scheme_actuals_between
        _scheme = await scheme_actuals_between(date_from, date_to)
    except Exception as _se:  # noqa: BLE001
        logger.warning(f"targets: scheme actuals unavailable: {_se}")
        _scheme = {"by_eid": {}, "by_name": {}, "by_branch": {}, "total": {"actual": 0.0, "count": 0}}

    # In year mode for the current year, scope actuals per-person to the
    # months that person has a target. This makes the year view honest:
    # if you uploaded only May targets, year mode shows May vs May, not
    # May target vs Jan-May YTD actuals (the "in millions" complaint).
    scope_by_person = bool(ytd_filter_max_month) and ytd_filter_max_month < 12

    # pt.356 — per-SALESPERSON actual GP = shared salesman-incentive GP (same
    # figure as the staff card / Performance Review / Audit); store GP above stays TRUE.
    _sp_inc_gp = await incentive_gp_expr(date_from, date_to)
    if scope_by_person:
        # Per-month aggregation — we'll filter rows by per-person months.
        sp_actuals_pipeline = [
            {"$match": match_filter},
            {"$addFields": {
                "_row_gp": _sp_inc_gp,
                "_month": {"$toInt": {"$substr": ["$date", 5, 2]}},
            }},
            {"$group": {
                "_id": {"sp": "$sales_person", "month": "$_month"},
                "actual": {"$sum": "$sales_amount"},
                "gp_actual": {"$sum": "$_row_gp"},
            }}
        ]
        sp_actual_rows = await db[SALES_COL].aggregate(sp_actuals_pipeline).to_list(None)
        sp_actuals: Dict[str, float] = {}
        sp_gp_actuals: Dict[str, float] = {}
        for r in sp_actual_rows:
            sp_name = r["_id"].get("sp")
            mth = r["_id"].get("month")
            if not sp_name or not mth:
                continue
            sp_name = _cn(sp_name)
            # Apples-to-apples: count sales actuals only for months that
            # had a SALES target, and GP actuals only for months that had
            # a GP target. Falls back to "count everything" when person
            # has no target uploaded so the leaderboard still shows them.
            sales_months = emp_sales_target_months.get(sp_name)
            gp_months = emp_gp_target_months.get(sp_name)
            has_any_target = bool(sales_months or gp_months)

            if not has_any_target:
                # No target uploaded → use all months (legacy fallback).
                sp_actuals[sp_name] = sp_actuals.get(sp_name, 0) + (r.get("actual") or 0)
                sp_gp_actuals[sp_name] = sp_gp_actuals.get(sp_name, 0) + (r.get("gp_actual") or 0)
            else:
                if sales_months and mth in sales_months:
                    sp_actuals[sp_name] = sp_actuals.get(sp_name, 0) + (r.get("actual") or 0)
                if gp_months and mth in gp_months:
                    sp_gp_actuals[sp_name] = sp_gp_actuals.get(sp_name, 0) + (r.get("gp_actual") or 0)
        sp_actuals = {k: round(v, 2) for k, v in sp_actuals.items()}
        sp_gp_actuals = {k: round(v, 2) for k, v in sp_gp_actuals.items()}
    else:
        sp_actuals_pipeline = [
            {"$match": match_filter},
            {"$addFields": {"_row_gp": _sp_inc_gp}},
            {"$group": {
                "_id": "$sales_person",
                "actual": {"$sum": "$sales_amount"},
                "gp_actual": {"$sum": "$_row_gp"},
            }}
        ]
        sp_actual_rows = await db[SALES_COL].aggregate(sp_actuals_pipeline).to_list(None)
        sp_actuals, sp_gp_actuals = {}, {}
        for r in sp_actual_rows:
            if not r["_id"]:
                continue
            _k = _cn(r["_id"])
            sp_actuals[_k] = sp_actuals.get(_k, 0) + (r["actual"] or 0)
            sp_gp_actuals[_k] = sp_gp_actuals.get(_k, 0) + (r.get("gp_actual", 0) or 0)
        sp_actuals = {k: round(v, 2) for k, v in sp_actuals.items()}
        sp_gp_actuals = {k: round(v, 2) for k, v in sp_gp_actuals.items()}

    all_sps = set(list(emp_targets.keys()) + list(emp_gp_targets.keys()) + list(emp_scheme_targets.keys())
                  + list(sp_actuals.keys()) + list(sp_gp_actuals.keys()))

    # (employee codes — "046 — SAMBASIVA PAILA" — and the dominant invoice branch were resolved above, pt.405)
    sp_rows = []
    # v-2026-08-04 — Scoped callers (director/manager) must NEVER see a person
    # surfaced under a branch OUTSIDE their scope. A staffer who held an in-scope
    # target (or billed in-scope) but has since TRANSFERRED to another store would
    # otherwise appear under their NEW home branch, making a HAMDAN director think
    # he can see SAFARI MALL / MUSAFFAH / KARAMA people. Clamp the displayed branch
    # to the allowed set (the data itself was already scoped by allowed_branches).
    _allowed_norm = {_nb(b) for b in allowed_branches} if allowed_branches is not None else None
    for sp in all_sps:
        if not sp:
            continue
        # Hide directors / managers / management / HO / accounts from the
        # leaderboard — the user asked specifically: "I don't want to show
        # directors or HO employees in the list."
        if any(a.strip().upper() in exclude_names for a in _alias_names.get(sp, [sp])):
            continue
        target = round(emp_targets.get(sp, 0), 2)
        gp_target = round(emp_gp_targets.get(sp, 0), 2)
        # v212.8 (18/05/2026): full-month (un-prorated) targets exposed
        # alongside the prorated values so the mobile UI can render
        # "Target: AED 16,300 for 4 days · Monthly: AED 112,100" — fixes the
        # user-reported confusion where the on-screen target didn't match
        # the uploaded value.
        target_full = round(emp_targets_full.get(sp, 0), 2)
        gp_target_full = round(emp_gp_targets_full.get(sp, 0), 2)
        actual = sp_actuals.get(sp, 0)
        gp_actual = sp_gp_actuals.get(sp, 0)
        # Effective achievement %: GP-vs-GP when only gp_target is set
        # (matches frontend TargetCard logic). Sales-vs-sales otherwise.
        if gp_target > 0 and target == 0:
            pct = (gp_actual / gp_target * 100) if gp_target > 0 else 0
        elif target > 0:
            pct = (actual / target * 100) if target > 0 else 0
        else:
            pct = -1  # no target set → push to bottom of the ranking
        # Sorted list of months that contributed to this row's totals — so
        # the UI can render "Calculated from: May 2026" tooltips.
        sales_months_list = sorted(emp_sales_target_months.get(sp, set()))
        gp_months_list = sorted(emp_gp_target_months.get(sp, set()))
        _branch_label = (_nb(_home_override.get(sp.strip().upper()) or name_to_branch.get(sp) or emp_branch.get(sp) or sp_invoice_branch.get(sp) or "") or "Unassigned")
        if _allowed_norm is not None and _nb(_branch_label) not in _allowed_norm:
            # Fall back to the in-scope branch we DO have for them (their in-scope
            # target row or the store where they billed within scope).
            _inscope = _nb(emp_branch.get(sp) or sp_invoice_branch.get(sp) or "")
            _branch_label = _inscope if _inscope in _allowed_norm else (sorted(_allowed_norm)[0] if _allowed_norm else _branch_label)
        # pt.389 — scheme done by this seller in the window: by employee code first, canonical name as fallback
        _sc_key = name_to_code.get(sp) or emp_eid.get(sp) or ""
        _sc = _scheme["by_eid"].get(_sc_key) or _scheme["by_name"].get(_normalize_person_name(sp)) or {"actual": 0.0, "count": 0}
        sp_rows.append({
            "type": "salesperson",
            "name": sp,
            "employee_code": name_to_code.get(sp, ""),
            "branch": _branch_label,
            "target": target,
            "gp_target": gp_target,
            # v212.8 (18/05/2026): full-month un-prorated targets so mobile
            # can show both numbers when a custom date range narrows the
            # display.
            "target_full": target_full,
            "gp_target_full": gp_target_full,
            "actual": actual,
            "gp_actual": gp_actual,
            "scheme_target": round(emp_scheme_targets.get(sp, 0), 2),
            "scheme_target_full": round(emp_scheme_targets_full.get(sp, 0), 2),
            "scheme_actual": round(float(_sc.get("actual") or 0), 2),
            "scheme_count": int(_sc.get("count") or 0),
            "sales_target_months": sales_months_list,
            "gp_target_months": gp_months_list,
            "last_updated_at": emp_latest_updated_at.get(sp, ""),
            "uploaded_by": emp_latest_assigned_by.get(sp, ""),
            "_pct": round(pct, 2),
        })
    # Salesperson rows ranked by achievement % desc — highest first, no-target
    # rows last.
    # pt.389 — the same seller can appear under two sales names (e.g. "AJNAS" / "AJNAS AJNAS" → code 045); credit the
    # scheme figures to ONE of them (the row with the larger sales actual) so sums don't double-count.
    _seen_codes: Dict[str, dict] = {}
    for r in sorted(sp_rows, key=lambda x: -(x.get("actual") or 0)):
        code = r.get("employee_code") or ""
        if not code or not (r.get("scheme_actual") or r.get("scheme_target")):
            continue
        if code in _seen_codes:
            r["scheme_actual"], r["scheme_count"], r["scheme_target"], r["scheme_target_full"] = 0.0, 0, 0.0, 0.0
        else:
            _seen_codes[code] = r
    # pt.389 — branch rows are built AFTER the salesperson loop so store scheme targets (Σ sellers) are known.
    branch_rows = []
    all_branches = set(list(branch_targets.keys()) + list(branch_actuals.keys()))
    # pt.389 — store scheme target = Σ of its sellers' scheme targets (already pro-rated); actual by store_branch
    _br_scheme_t: Dict[str, float] = {}
    for _sp, _amt in emp_scheme_targets.items():
        _b = _nb(emp_branch.get(_sp) or "")
        if _b:
            _br_scheme_t[_b] = _br_scheme_t.get(_b, 0) + _amt
    _br_scheme_t_full: Dict[str, float] = {}
    for _sp, _amt in emp_scheme_targets_full.items():
        _b = _nb(emp_branch.get(_sp) or "")
        if _b:
            _br_scheme_t_full[_b] = _br_scheme_t_full.get(_b, 0) + _amt
    for br in all_branches:
        target = round(branch_targets.get(br, 0), 2)
        actual = branch_actuals.get(br, 0)
        gp_actual = branch_gp_actuals.get(br, 0)
        # Branch achievement: sales-based when target > 0; GP-based otherwise
        # (matches the frontend TargetCard logic).
        _bgt = branch_gp_targets.get(br, 0)
        pct = (actual / target * 100) if target > 0 else (gp_actual / _bgt * 100) if _bgt > 0 else 0
        _bsc = _scheme["by_branch"].get(_nb(br)) or {"actual": 0.0, "count": 0}
        branch_rows.append({
            "type": "branch",
            "name": br,
            "target": target,
            # v212.8 (18/05/2026): full-month un-prorated target so mobile
            # can display both values for clarity.
            "target_full": round(branch_targets_full.get(br, 0), 2),
            "actual": actual,
            "gp_actual": gp_actual,
            "gp_target": round(branch_gp_targets.get(br, 0), 2),
            "gp_target_full": round(branch_gp_targets_full.get(br, 0), 2),
            "is_silver": "SILVER" in br.upper(),
            "scheme_target": round(_br_scheme_t.get(_nb(br), 0), 2),
            "scheme_target_full": round(_br_scheme_t_full.get(_nb(br), 0), 2),
            "scheme_actual": round(float(_bsc.get("actual") or 0), 2),
            "scheme_count": int(_bsc.get("count") or 0),
            "_pct": round(pct, 2),
        })
    # Branch rows ranked by achievement % desc.
    branch_rows.sort(key=lambda r: r.get("_pct", 0), reverse=True)
    for r in branch_rows:
        r.pop("_pct", None)
        items.append(r)

    sp_rows.sort(key=lambda r: r.get("_pct", 0), reverse=True)
    for r in sp_rows:
        r.pop("_pct", None)
        items.append(r)

    _payload = {
        "items": items,
        "date_from": date_from,
        "date_to": date_to,
        "target_proration": round(target_proration, 4),
    }
    _TVA_CACHE[_ck] = (_tva_time.time(), _payload)
    return _payload




