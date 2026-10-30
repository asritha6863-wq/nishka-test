# ruff: noqa: F403, F405
"""Incentive (my-bills, summary, audit, top-salespeople) endpoints — extracted verbatim from the former
routes/sales_dashboard.py (package split, v213.117). Logic unchanged;
shared names (router, constants, helpers, imports) come from `.core`."""
from .core import *  # noqa: F401,F403
from .dashboard import get_dashboard_v2  # noqa: F401
from helpers.incentive_exempt import incentive_gp_expr  # noqa: E402


@router.get("/my-bills/{employee_id}")
async def get_my_bills(
    employee_id: str,
    year: int = Query(..., ge=2020, le=2100),
    month: int = Query(..., ge=1, le=12),
    limit: int = Query(50, ge=1, le=200),
):
    """Return the logged-in salesperson's invoices for a given month,
    grouped to one row per bill (since each invoice can span multiple
    article rows).

    Powers the "My Bills" mini-timeline on the Incentives tab. Strictly
    scoped to the caller's own sales_person — no other-salesperson data is
    ever returned by this endpoint.
    """
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "role": 1})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user_name = user.get("name") or ""
    # Date range for the month
    from datetime import date
    start = date(year, month, 1).isoformat()
    end = date(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1).isoformat()

    # pt.303 — every POS spelling that resolves to THIS employee (alias / exact /
    # first-name rule), not just the HR name — 'AJNAS' bills belong to 045.
    from helpers.salesperson_match import resolve_salesperson_codes
    _month_names = await db[SALES_COL].distinct("sales_person", {"date": {"$gte": start, "$lt": end}})
    _codes = await resolve_salesperson_codes(db, [n for n in _month_names if n])
    my_names = {user_name} | {n for n, info in _codes.items() if str(info.get("code")) == str(employee_id)}

    # Salesman-incentive GP (zero-making / exempt pieces: making & stone cost
    # forgiven) alongside the TRUE store GP, so a bill can be tagged "promo piece".
    from helpers.incentive_exempt import get_exempt_barcodes, get_zero_making_threshold, get_returned_barcodes
    _inc_gp = build_incentive_gp_expr(await get_exempt_barcodes(), await get_zero_making_threshold(),
                                      await get_returned_barcodes(start, end))
    pipeline = [
        {"$match": {
            "sales_person": {"$in": sorted(my_names)},
            "date": {"$gte": start, "$lt": end},
        }},
        {"$addFields": {"_row_gp": SAFE_GP_EXPR, "_row_inc_gp": _inc_gp}},
        {"$group": {
            "_id": "$invoice_no",
            "date": {"$first": "$date"},
            "branch": {"$first": "$branch"},
            "total_sales": {"$sum": "$net_amount"},
            "total_gp": {"$sum": "$_row_gp"},
            "incentive_gp": {"$sum": "$_row_inc_gp"},
            "promo_pieces": {"$sum": {"$cond": [{"$gt": [{"$subtract": ["$_row_inc_gp", "$_row_gp"]}, 0.01]}, 1, 0]}},
            "article_count": {"$sum": 1},
            "is_return": {"$max": "$is_return"},
        }},
        {"$sort": {"date": -1, "_id": -1}},
        {"$limit": limit},
        {"$project": {
            "_id": 0,
            "invoice_no": "$_id",
            "date": 1,
            "branch": 1,
            "total_sales": {"$round": ["$total_sales", 2]},
            "total_gp": {"$round": ["$total_gp", 2]},
            "incentive_gp": {"$round": ["$incentive_gp", 2]},
            "promo_adjustment": {"$round": [{"$subtract": ["$incentive_gp", "$total_gp"]}, 2]},
            "promo_pieces": 1,
            "gp_pct": {
                "$cond": [
                    {"$gt": ["$total_sales", 0]},
                    {"$round": [{"$multiply": [{"$divide": ["$total_gp", "$total_sales"]}, 100]}, 1]},
                    0,
                ]
            },
            "article_count": 1,
            "is_return": 1,
        }},
    ]
    bills = await db[SALES_COL].aggregate(pipeline).to_list(None)

    # Running averages across all returned bills (for the threshold dot).
    total_sales_sum = sum(b.get("total_sales", 0) or 0 for b in bills) or 0
    total_gp_sum = sum(b.get("total_gp", 0) or 0 for b in bills) or 0
    avg_gp_pct = round((total_gp_sum / total_sales_sum) * 100, 1) if total_sales_sum > 0 else 0

    # Tag every bill as 'above' / 'below' the user's own avg threshold so the
    # UI can render green / red dots without re-computing.
    for b in bills:
        b["above_avg_gp"] = (b.get("gp_pct", 0) >= avg_gp_pct) if avg_gp_pct > 0 else True
        # pt.303 — "promo piece" tag: the bill holds a zero-making / exempt piece whose
        # making or stone cost is forgiven for the incentive (true GP < incentive GP).
        b["promo_piece"] = (b.get("promo_adjustment") or 0) > 0.01
        b["true_gp_negative"] = (b.get("total_gp") or 0) < 0
    promo_bills = [b for b in bills if b.get("promo_piece")]

    return {
        "employee_id": employee_id,
        "user_name": user_name,
        "sales_names": sorted(my_names),
        "year": year,
        "month": month,
        "avg_gp_pct": avg_gp_pct,
        "bill_count": len(bills),
        "total_sales": round(total_sales_sum, 2),
        "total_gp": round(total_gp_sum, 2),
        "total_incentive_gp": round(sum(b.get("incentive_gp", 0) or 0 for b in bills), 2),
        "promo_bill_count": len(promo_bills),
        "promo_added_back": round(sum(b.get("promo_adjustment", 0) or 0 for b in promo_bills), 2),
        "promo_loss_bills": sum(1 for b in promo_bills if b.get("true_gp_negative")),
        "bills": bills,
    }


@router.get("/my-incentive-summary/{employee_id}")
async def get_my_incentive_summary(
    employee_id: str,
    year: int = Query(...),
    months_back: int = Query(3, ge=1, le=12),
):
    """Roll up an employee's sales incentive across the last N months so the
    'Total Earned' card on the Incentives tab can show a real cumulative
    figure instead of zero.

    Returns per-month breakdown plus annual aggregates: total direct payout
    (the 75% the employee actually pockets), total pool contribution (kept
    for HR visibility), and total special-duty AED.
    """
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Build the (year, month) tuples we want to query, including the current.
    now = datetime.now(timezone.utc) + timedelta(hours=4)  # UAE
    today_year = now.year
    today_month = now.month
    target_months: list[tuple[int, int]] = []
    y, m = today_year, today_month
    for _ in range(months_back):
        target_months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    # Keep only months <= today and only the requested year (or one prior).
    target_months = [(yy, mm) for (yy, mm) in target_months if (yy, mm) <= (today_year, today_month)]

    # Fan-out the per-month dashboard calls in parallel so increasing
    # months_back from 3 → 6 doesn't multiply the tab's load time. Each
    # board call is a multi-aggregation pipeline so this matters a lot.
    import asyncio as _aio

    async def _safe_board(yy: int, mm: int):
        try:
            return (yy, mm, await get_dashboard_v2(
                employee_id=employee_id, period="month", year=yy, month=mm,
                from_date=None, to_date=None, branch=None, article_type=None,
            ))
        except HTTPException:
            return (yy, mm, None)

    boards = await _aio.gather(*[_safe_board(yy, mm) for (yy, mm) in target_months])
    # Also fan-out special-duty lookups.
    sd_setting = await db["incentive_settings"].find_one(
        {"is_active": True}, {"_id": 0, "special_duty_aed_per_day": 1},
    )
    sd_rate = (sd_setting or {}).get("special_duty_aed_per_day") or 0

    months_payload: list[dict] = []
    total_direct = 0.0
    total_pool = 0.0
    total_gross = 0.0
    total_special_duty = 0.0
    for (yy, mm, board) in boards:
        if not board:
            continue
        md = (board or {}).get("my_data") or {}
        inc = md.get("incentive") or {}
        direct = float(inc.get("direct_to_staff", inc.get("total_incentive", 0)) or 0)
        pool = float(inc.get("common_pool_contribution", 0) or 0)
        gross = float(inc.get("gross_incentive", direct + pool) or 0)
        sd_doc = await db["special_duty_log"].find_one(
            {"employee_id": employee_id, "year": yy, "month": mm}, {"_id": 0, "days": 1},
        )
        days = (sd_doc or {}).get("days", 0) or 0
        sd_aed = round(days * sd_rate, 2)

        months_payload.append({
            "year": yy, "month": mm,
            # Expose Sales% and GP% separately so the frontend can render
            # two distinct sparklines — historically only `achievement_pct`
            # was exposed (= gp_achievement_pct preferred).
            "sales_achievement_pct": md.get("achievement_pct") or 0,
            "gp_achievement_pct": md.get("gp_achievement_pct") or 0,
            "achievement_pct": md.get("gp_achievement_pct") or md.get("achievement_pct") or 0,
            "eligible": inc.get("eligible", True),
            "direct_to_staff": round(direct, 2),
            "common_pool_contribution": round(pool, 2),
            "gross_incentive": round(gross, 2),
            "special_duty_aed": sd_aed,
            "total_payout": round(direct + sd_aed, 2),
        })
        total_direct += direct
        total_pool += pool
        total_gross += gross
        total_special_duty += sd_aed

    return {
        "employee_id": employee_id,
        "user_name": user.get("name"),
        "months_back": months_back,
        "year": year,
        "months": months_payload,
        "total_direct": round(total_direct, 2),
        "total_common_pool": round(total_pool, 2),
        "total_gross": round(total_gross, 2),
        "total_special_duty": round(total_special_duty, 2),
        # Headline number for the 'Total Earned' card — what the employee
        # actually takes home before scheme incentives.
        "total_earned": round(total_direct + total_special_duty, 2),
    }


# ============ COMPARE TO PEERS — anonymous branch trend ============

@router.get("/branch-incentive-trend/{employee_id}")
async def get_branch_incentive_trend(
    employee_id: str,
    months_back: int = Query(3, ge=1, le=6),
):
    """Anonymous branch peer-average payouts for the same N months returned
    by `/my-incentive-summary`. Powers the "Compare to peers" toggle on
    the Incentives tab — overlays a faint line on the salesperson's
    3-month trend bars so they can see where they stand vs the branch
    median, with zero name leakage.

    Privacy guarantees:
    - Returns only an anonymous average per month
    - Suppresses the average if fewer than 3 active salespeople in the
      branch that month (n<3 → returns null for that month).
    - Excludes the caller's own data from the average so the comparison
      is a true peer benchmark.
    """
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "name": 1, "branch_id": 1, "role": 1},
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    self_name = (user.get("name") or "").upper()
    branch_id = (user.get("branch_id") or "").upper()
    if not branch_id:
        return {
            "employee_id": employee_id, "branch": None, "months": [],
            "reason": "no_branch",
        }

    # Build target (year, month) list — same logic as my-incentive-summary
    # so the bars line up perfectly with the salesperson's own trend.
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    today_y, today_m = now.year, now.month
    months: list[tuple[int, int]] = []
    y, m = today_y, today_m
    for _ in range(months_back):
        months.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1

    # Resolve branch variants — the user's stored branch_id may be
    # "AL Karama" but the sales collection uses "KARAMA". Normalize the
    # user's branch and expand to every DB variant via the same logic
    # used by /v2/dashboard.
    user_branch_raw = (user.get("branch_id") or "").upper()
    sales_branches = await db[SALES_COL].distinct("branch")
    sales_set = {b.upper() for b in sales_branches if b}

    def _norm(s: str) -> str:
        s = s.upper().replace("AL ", "").replace("AL-", "").strip()
        out = []
        for c in s:
            if not out or c != out[-1]:
                out.append(c)
        return "".join(out)

    user_norm = _norm(user_branch_raw)
    branch_variants = set()
    for sb in sales_set:
        if sb in user_branch_raw or user_branch_raw in sb or _norm(sb) == user_norm:
            branch_variants.add(sb)
    branch_variants.update(get_all_variants(user_branch_raw))
    if not branch_variants:
        branch_variants = {user_branch_raw}
    branch_variants = list(branch_variants)

    setting = await get_incentive_setting()

    import calendar
    out_months: list[dict] = []
    for (yy, mm) in months:
        last_day = calendar.monthrange(yy, mm)[1]
        date_from = f"{yy}-{mm:02d}-01"
        date_to = f"{yy}-{mm:02d}-{last_day}"
        match = {
            "date": {"$gte": date_from, "$lte": date_to},
            "branch": {"$in": branch_variants},
        }
        # Aggregate per salesperson × article — enough data to run
        # calc_incentive for every peer. pt.356 — shared salesman-incentive GP.
        pipe = [
            {"$match": match},
            {"$addFields": {"_row_gp": await incentive_gp_expr(date_from, date_to)}},
            {"$group": {
                "_id": {"sp": "$sales_person", "art": "$article_type"},
                "gross_wt": {"$sum": "$gross_wt"},
                "sales": {"$sum": "$sales_amount"},
                "collected_making": {"$sum": "$collected_making"},
                "gp": {"$sum": "$_row_gp"},
                "pieces": {"$sum": {"$ifNull": ["$pcs", 0]}},
                "invoices": {"$addToSet": "$invoice_no"},
            }},
        ]
        rows = await db[SALES_COL].aggregate(pipe).to_list(None)
        # Roll up per salesperson
        per_sp: dict[str, dict] = {}
        for r in rows:
            sp = r["_id"]["sp"]
            cat = r["_id"]["art"]
            if sp not in per_sp:
                per_sp[sp] = {
                    "gold_gjw_wt": 0.0, "gold_gp": 0.0,
                    "diamond_making": 0.0, "diamond_gp": 0.0,
                    "precious_making": 0.0, "precious_gp": 0.0,
                    "uncut_making": 0.0, "uncut_gp": 0.0,
                    "total_pieces": 0, "total_bills": set(),
                    "total_sales": 0.0, "total_gp": 0.0,
                }
            b = per_sp[sp]
            b["total_pieces"] += int(r.get("pieces", 0) or 0)
            b["total_bills"].update(r.get("invoices") or [])
            b["total_sales"] += r.get("sales", 0) or 0
            b["total_gp"] += r.get("gp", 0) or 0
            if cat == "GJW":
                b["gold_gjw_wt"] += r.get("gross_wt", 0) or 0
                b["gold_gp"] += r.get("gp", 0) or 0
            elif cat == "GCGB":
                b["gold_gjw_wt"] += r.get("gross_wt", 0) or 0
                b["gold_gp"] += r.get("gp", 0) or 0
            elif cat in ("SJW", "SCSB"):
                # pt.252 — silver pays like diamond (Profit-column GP), not per-gram gold
                b["diamond_making"] += r.get("collected_making", 0) or 0
                b["diamond_gp"] += r.get("gp", 0) or 0
                b["silver_gp"] = b.get("silver_gp", 0.0) + (r.get("gp", 0) or 0)
                b["silver_wt"] = b.get("silver_wt", 0.0) + (r.get("gross_wt", 0) or 0)
            elif cat == "DJW":
                b["diamond_making"] += r.get("collected_making", 0) or 0
                b["diamond_gp"] += r.get("gp", 0) or 0
            elif cat == "PTJW":
                b["diamond_gp"] += r.get("gp", 0) or 0
            elif cat == "PRJW":
                b["precious_making"] += r.get("collected_making", 0) or 0
                b["precious_gp"] += r.get("gp", 0) or 0
            elif cat == "UDJW":
                b["uncut_making"] += r.get("collected_making", 0) or 0
                b["uncut_gp"] += r.get("gp", 0) or 0
        # Per-peer payouts (exclude self for true peer view)
        peer_payouts: list[float] = []
        for sp_name, b in per_sp.items():
            if sp_name and self_name and (sp_name.upper() == self_name or
                                          self_name in sp_name.upper() or
                                          sp_name.upper() in self_name):
                continue
            # Need GP target to compute achievement %. Fall back gracefully
            # if no target set — skip that peer rather than miscount.
            tdoc = await db[EMP_TARGETS_COL].find_one(
                {"year": yy, "month": mm, "employee_name": sp_name},
                {"_id": 0, "target_amount": 1, "gp_target_amount": 1},
            )
            sales_t = float((tdoc or {}).get("target_amount") or 0)
            gp_t = float((tdoc or {}).get("gp_target_amount") or 0)
            if sales_t <= 0 and gp_t <= 0:
                # No target — skip rather than feed 0% to calc_incentive
                continue
            ach_pct = (b["total_sales"] / sales_t * 100) if sales_t > 0 else (
                b["total_gp"] / gp_t * 100 if gp_t > 0 else 0
            )
            sd_input = {
                **b,
                "total_bills": len(b["total_bills"]),
            }
            sd_input.pop("total_sales", None); sd_input.pop("total_gp", None)
            inc = calc_incentive(ach_pct, sd_input, setting)
            direct = float(inc.get("direct_to_staff", inc.get("total_incentive", 0)) or 0)
            peer_payouts.append(direct)
        n = len(peer_payouts)
        avg = (sum(peer_payouts) / n) if n > 0 else 0.0
        median = 0.0
        if n > 0:
            srt = sorted(peer_payouts)
            mid = n // 2
            median = srt[mid] if n % 2 else (srt[mid - 1] + srt[mid]) / 2
        out_months.append({
            "year": yy, "month": mm,
            "peer_count": n,
            # Suppress when fewer than 3 peers — protects anonymity & gives
            # the user a clearer "not enough data" signal.
            "avg_direct_to_staff": round(avg, 2) if n >= 3 else None,
            "median_direct_to_staff": round(median, 2) if n >= 3 else None,
        })

    return {
        "employee_id": employee_id,
        "branch": branch_id,
        "months_back": months_back,
        "months": out_months,
    }


# ============ INCENTIVE AUDIT — retroactive top-up identifier ============

@router.get("/incentive-audit")
async def incentive_audit(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: str | None = Query(None),
    min_topup_aed: float = Query(0.0, ge=0),
    employee_id: Optional[str] = Query(None, description="Viewer — scopes the audit to their branch(es); HQ roles see all"),
    ledger: bool = Query(False, description="pt.361 — for a closed month, return the Finance ledger (Paid / Recalculated / Difference) when the viewer may see it"),
):
    """Per-salesperson incentive recompute with the corrected pieces math.

    Surfaces how much retroactive top-up each salesperson is owed because
    of the May-2026 `pieces` → `pcs` field-name bug — the pieces incentive
    silently came out to AED 0 since the 08/05 policy launched. This
    endpoint re-runs `calc_incentive` for everyone with sales in the
    period and exposes:
      • `direct_now`            — corrected 75% direct take
      • `direct_before_fix`     — what the buggy old math returned
                                  (i.e. without pieces)
      • `topup_owed`            — direct_now - direct_before_fix
                                  (= pieces_incentive × 75%)

    Filters: optional `branch` (case-insensitive variants resolved),
    optional `min_topup_aed` to hide noise.
    """
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    date_from = f"{year}-{month:02d}-01"
    date_to = f"{year}-{month:02d}-{last_day}"

    match: dict = {"date": {"$gte": date_from, "$lte": date_to}}
    # pt.450 — a branch filter means "people whose HOME store is this branch" (same rule as Performance Review / Payout
    # Sheet), so a seller's bills rung at another till still count for them. The filter is applied AFTER the per-person
    # roll-up (see `_keep_row` below) instead of dropping those bills here.
    _want_branch = None
    if branch:
        from helpers.branch_scope import normalize_branch as _nb_req
        _want_branch = _nb_req(branch)

    # Viewer scoping (privacy): a manager/director only sees their own branch(es);
    # HQ roles (None) see all. Out-of-scope → force an impossible match so the
    # pipeline returns 0 rows and the normal (fully-shaped) empty response flows.
    _viewer_allowed = None  # None = full company view; else set of allowed (normalized) branches
    if employee_id:
        from helpers.branch_scope import get_user_allowed_branches, normalize_branch
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            _viewer_allowed = set(allowed)
            if not allowed or (branch and normalize_branch(branch) not in set(allowed)):
                match["branch"] = "__NONE__"
            # in-scope: rows are kept by HOME branch after the roll-up (pt.450), not by till here

    # pt.356 — the audit recomputes the INCENTIVE, so each row's GP is the shared
    # salesman-incentive GP (same expression as the staff card / Payout Sheet).
    pipe = [
        {"$match": match},
        {"$addFields": {"_row_gp": await incentive_gp_expr(date_from, date_to)}},
        {"$group": {
            "_id": {"sp": "$sales_person", "branch": "$branch", "art": "$article_type"},
            "gross_wt": {"$sum": "$gross_wt"},
            "sales": {"$sum": "$sales_amount"},
            "collected_making": {"$sum": "$collected_making"},
            "gp": {"$sum": "$_row_gp"},
            "pieces": {"$sum": {"$ifNull": ["$pcs", 0]}},
            "invoices": {"$addToSet": "$invoice_no"},
        }},
    ]
    rows = await db[SALES_COL].aggregate(pipe).to_list(None)

    # Roll up per salesperson
    per_sp: dict[str, dict] = {}
    for r in rows:
        sp = r["_id"]["sp"]
        br = r["_id"]["branch"]
        cat = r["_id"]["art"]
        if sp not in per_sp:
            per_sp[sp] = {
                "name": sp, "branch": br,
                "gold_gjw_wt": 0.0, "gold_gp": 0.0,
                "diamond_making": 0.0, "diamond_gp": 0.0,
                "precious_making": 0.0, "precious_gp": 0.0,
                "uncut_making": 0.0, "uncut_gp": 0.0,
                "total_pieces": 0, "total_bills": set(),
                "total_sales": 0.0, "total_gp": 0.0,
                "_by_branch": {},
            }
        b = per_sp[sp]
        b["total_pieces"] += int(r.get("pieces", 0) or 0)
        b["total_bills"].update(r.get("invoices") or [])
        b["total_sales"] += r.get("sales", 0) or 0
        b["total_gp"] += r.get("gp", 0) or 0
        # v213.232 — per-till-branch tally for the cross-branch "also rang" note.
        _bbt = b["_by_branch"].setdefault(br, {"bills": set(), "amount": 0.0})
        _bbt["bills"].update(r.get("invoices") or [])
        _bbt["amount"] += r.get("sales", 0) or 0
        r_wt = r.get("gross_wt", 0) or 0
        r_gp = r.get("gp", 0) or 0
        if cat == "GJW":
            b["gold_gjw_wt"] += r_wt
            b["gold_gp"] += r_gp
        elif cat == "GCGB":
            b["gold_gjw_wt"] += r_wt
            b["gold_gp"] += r_gp
        elif cat in ("SJW", "SCSB"):
            # pt.252 — silver pays like diamond (Profit-column GP), not per-gram gold
            b["diamond_making"] += r.get("collected_making", 0) or 0
            b["diamond_gp"] += r_gp
            b["silver_gp"] = b.get("silver_gp", 0.0) + r_gp
            b["silver_wt"] = b.get("silver_wt", 0.0) + r_wt
        elif cat == "DJW":
            b["diamond_making"] += r.get("collected_making", 0) or 0
            b["diamond_gp"] += r_gp
        elif cat == "PTJW":
            b["diamond_gp"] += r_gp
        elif cat == "PRJW":
            b["precious_making"] += r.get("collected_making", 0) or 0
            b["precious_gp"] += r_gp
        elif cat == "UDJW":
            b["uncut_making"] += r.get("collected_making", 0) or 0
            b["uncut_gp"] += r_gp

    setting = await get_incentive_setting()
    pool_pct = float(setting.get("common_pool_pct") or 0)
    pool_pct = max(0.0, min(100.0, pool_pct))
    direct_pct = (100.0 - pool_pct) / 100.0

    # v213.232 — show each salesperson under their CURRENT Employee-Management
    # home branch (users.branch_id) — matching Performance Review + the Top
    # Salespeople / Sales Report PDFs — instead of the first-seen invoice branch
    # (which mislabels transferred sellers like RAMSAD HAMDAN->MUSAFFAH).
    from helpers.branch_attribution import build_branch_override_map
    from helpers.branch_scope import normalize_branch as _nb_aud
    _aud_home_map = await build_branch_override_map(db)
    _aud_home_norm = {" ".join(k.split()): v for k, v in _aud_home_map.items()}

    # PERF: batch-load targets + user employee_ids ONCE (was 2 awaited DB
    # round-trips PER salesperson → hundreds of sequential queries → ~22s load).
    # v213.246 — attach targets by EMPLOYEE CODE (resolve each target's
    # employee_name via the shared resolver) and keep the most-recently-updated
    # row per employee — the SAME rule the Payout Sheet uses. This makes the
    # Incentive Audit and the Payout Sheet agree even when a target is stored
    # under a POS spelling that drifts month-to-month (e.g. 'NITHYALAKSHMI M'
    # vs the canonical 'NITHYALAKSHMI MUPPIDATHI'). Falls back to raw-name match.
    from helpers.salesperson_match import resolve_salesperson_codes
    _tgt_rows = await db[EMP_TARGETS_COL].find(
        {"year": year, "month": month},
        {"_id": 0, "employee_name": 1, "employee_id": 1, "target_amount": 1, "gp_target_amount": 1, "updated_at": 1},
    ).to_list(None)

    def _ua_cmp(t):
        return str(t.get("updated_at") or "").replace(" ", "T")[:26]

    _tgt_name_codes = await resolve_salesperson_codes(
        db, list({(_t.get("employee_name") or "").strip() for _t in _tgt_rows if (_t.get("employee_name") or "").strip()})
    )
    _target_by_name: dict[str, dict] = {}
    _target_by_code: dict[str, dict] = {}
    for _t in _tgt_rows:
        _nm = (_t.get("employee_name") or "").strip()
        if not _nm:
            continue
        if _nm not in _target_by_name or _ua_cmp(_t) >= _ua_cmp(_target_by_name[_nm]):
            _target_by_name[_nm] = _t
        _info = _tgt_name_codes.get(_nm)
        # pt.299 — the stored employee_id is the identity; name resolution is the fallback.
        _code = str(_t.get("employee_id") or "").strip() or (_info.get("code") if _info else None)
        if _code and (_code not in _target_by_code or _ua_cmp(_t) >= _ua_cmp(_target_by_code[_code])):
            _target_by_code[_code] = _t
    # Resolve salesperson → employee code via the shared resolver (manual alias
    # → exact name → safe token-subset). Fixes "—" codes for short/typo invoice
    # names like "ABIN" → 119 or "BELCHMAN JR ONGAYO GUNDAYA" → 156. Batched +
    # 60s-cached, so no per-row DB round-trips.
    _codes = await resolve_salesperson_codes(db, list(per_sp.keys()))

    # ── OPTION A (user-approved) — the pool 25% top-up is DISTRIBUTED to the
    # configured pool recipients (incentive_pool_distribution), NOT shown as each
    # seller's own contribution. Each branch's store-pool top-up goes to that
    # branch's store recipients; the HO-pool top-up goes to the HO recipients
    # (same "explicit % else split remainder equally" rule as the Payout Sheet).
    # Sellers who are not configured recipients show ﷼0 pool; configured
    # recipients with no direct sales are ADDED so their received share shows.
    # Everything is gated to the viewer's branch scope for privacy.
    from helpers.branch_scope import normalize_branch as _nb_pool
    if branch:
        _bf = _nb_pool(branch)
        _allowed_branches = ({_bf} & _viewer_allowed) if _viewer_allowed is not None else {_bf}
    else:
        _allowed_branches = _viewer_allowed  # None = full company

    raw_rows: list[dict] = []
    branch_store_pool_topup: dict[str, float] = {}
    ho_pool_topup_total = 0.0
    # pt.358 — capped bills still under review this month, per seller (director sees why GP looks low)
    from helpers.gp_flags import under_review_by_salesperson, under_review_for
    _ur_map = await under_review_by_salesperson(date_from, date_to)

    for sp_name, b in per_sp.items():
        # Lookup target to get achievement % — by employee code first (robust to
        # POS spelling drift), then raw-name fallback (batched above).
        _sp_code = (_codes.get(sp_name) or {}).get("code")
        tdoc = (_target_by_code.get(_sp_code) if _sp_code else None) or _target_by_name.get(sp_name)
        sales_t = float((tdoc or {}).get("target_amount") or 0)
        gp_t = float((tdoc or {}).get("gp_target_amount") or 0)
        if sales_t <= 0 and gp_t <= 0:
            ach_pct = 0
        else:
            ach_pct = (b["total_sales"] / sales_t * 100) if sales_t > 0 else (
                b["total_gp"] / gp_t * 100
            )

        # employee_id for the salesperson name (alias-aware; may still be
        # missing for ad-hoc names with no confident match).
        emp_id = (_codes.get(sp_name) or {}).get("code")

        # Target this seller was measured against (sales target if set, else GP).
        _target_amt = sales_t if sales_t > 0 else gp_t
        _target_metric = "sales" if sales_t > 0 else ("gp" if gp_t > 0 else "none")

        sd_input = {
            k: b[k] for k in (
                "gold_gjw_wt", "diamond_making", "precious_making", "uncut_making",
                "gold_gp", "diamond_gp", "precious_gp", "uncut_gp", "total_pieces",
            )
        }
        sd_input["total_bills"] = len(b["total_bills"])
        # Corrected math — includes pieces incentive.
        inc_now = calc_incentive(ach_pct, sd_input, setting)
        # Simulate the pre-fix math (pieces always read as 0).
        sd_before = dict(sd_input, total_pieces=0)
        inc_before = calc_incentive(ach_pct, sd_before, setting)
        direct_now = float(inc_now.get("direct_to_staff") or 0)
        direct_before = float(inc_before.get("direct_to_staff") or 0)
        topup = round(direct_now - direct_before, 2)
        pieces_inc = float(inc_now.get("pieces_incentive") or 0)

        _ak = (sp_name or "").strip().upper()
        _ahb = _aud_home_map.get(_ak) or _aud_home_norm.get(" ".join(_ak.split()))
        _disp_branch = _nb_aud(_ahb) if _ahb else b["branch"]
        # v213.232 — cross-branch ("transfer") note: bills rung outside the home
        # branch this period. Only for known employees; empty otherwise.
        _xb = []
        if _ahb:
            for _b2, _v2 in (b.get("_by_branch") or {}).items():
                if _nb_aud(_b2) != _disp_branch and _v2["bills"]:
                    _xb.append({"branch": _nb_aud(_b2), "bills": len(_v2["bills"]), "amount": round(_v2["amount"], 2)})
            _xb.sort(key=lambda x: (-x["bills"], -x["amount"]))

        # Pool CONTRIBUTION from this correction, split store vs HO — accumulated
        # into the branch/HO pools that get distributed to recipients below.
        _store_c = round(float(inc_now.get("store_pool_contribution") or 0) - float(inc_before.get("store_pool_contribution") or 0), 2)
        _ho_c = round(float(inc_now.get("ho_pool_contribution") or 0) - float(inc_before.get("ho_pool_contribution") or 0), 2)
        _bkey = _nb_pool(_disp_branch)
        if _store_c:
            branch_store_pool_topup[_bkey] = round(branch_store_pool_topup.get(_bkey, 0.0) + _store_c, 4)
        ho_pool_topup_total += _ho_c

        raw_rows.append({
            "employee_id": emp_id,
            "name": sp_name,
            "branch": _disp_branch,
            "cross_branch": _xb,
            "total_sales": round(b["total_sales"], 2),
            "total_gp": round(b["total_gp"], 2),
            "achievement_pct": round(ach_pct, 1),
            "total_pieces": b["total_pieces"],
            "total_bills": len(b["total_bills"]),
            "pieces_incentive": round(pieces_inc, 2),
            "direct_now": round(direct_now, 2),
            "direct_before_fix": round(direct_before, 2),
            "topup_owed": topup,
            "pool_topup_owed": 0.0,  # filled by the distribution pass below
            "target_amount": round(_target_amt, 2),
            "target_metric": _target_metric,
            "full_pool_share": 0.0,  # full MONTHLY pool share (from Payout Sheet); filled below
            "under_review_count": under_review_for(_ur_map, sp_name)["count"],
            "under_review_gp": under_review_for(_ur_map, sp_name)["excluded_gp"],
            "eligible": bool(inc_now.get("eligible")),
            "min_eligibility_pct": float(inc_now.get("min_eligibility_pct") or 0),
        })

    # pt.450 — keep people by HOME branch: the requested branch and / or the viewer's scope.
    def _keep_row(row: dict) -> bool:
        rb = _nb_pool(row.get("branch") or "")
        if _want_branch and rb != _want_branch:
            return False
        if _viewer_allowed is not None and rb not in _viewer_allowed:
            return False
        return True

    raw_rows = [r for r in raw_rows if _keep_row(r)]

    # Distribute each pool's top-up to its configured recipients.
    from routes.incentive_pool import DIST_COLLECTION, DIST_ID, _effective_pcts
    _dist = await db[DIST_COLLECTION].find_one({"_id": DIST_ID}) or {}
    _store_cfg = _dist.get("store_recipients", {}) or {}
    _ho_cfg = _dist.get("ho_recipients", []) or []
    pool_received_by_id: dict[str, float] = {}

    def _distribute_pool(cfg_list, amount):
        if amount <= 0 or not cfg_list:
            return
        for r in _effective_pcts(cfg_list):
            eid = str(r.get("employee_id") or "").strip()
            if not eid:
                continue
            pool_received_by_id[eid] = pool_received_by_id.get(eid, 0.0) + amount * float(r.get("pct") or 0) / 100.0

    for _bk, _amt in branch_store_pool_topup.items():
        if _allowed_branches is None or _bk in _allowed_branches:
            _distribute_pool(_store_cfg.get(_bk, []), _amt)
    # HO pool is company-wide — only surface it in the full (unscoped) view so a
    # branch-scoped viewer never sees Head-Office recipients.
    if _allowed_branches is None:
        _distribute_pool(_ho_cfg, ho_pool_topup_total)

    # Full MONTHLY pool share per recipient (from the Payout Sheet distribution) —
    # so the audit/export can show the retroactive TOP-UP alongside each
    # recipient's FULL monthly pool share in one document. Company-wide compute
    # (60s-cached); mapped by employee_id.
    full_pool_by_id: dict[str, float] = {}
    try:
        from routes.incentive_pool import _build_payout_data_cached
        _pd = await _build_payout_data_cached(year, month)
        for _st in (_pd.get("stores") or []):
            for _r in (_st.get("recipients") or []):
                _rid = str(_r.get("employee_id") or "").strip()
                if _rid:
                    full_pool_by_id[_rid] = round(full_pool_by_id.get(_rid, 0.0) + float(_r.get("amount") or 0), 2)
        for _r in ((_pd.get("ho_pool") or {}).get("recipients") or []):
            _rid = str(_r.get("employee_id") or "").strip()
            if _rid:
                full_pool_by_id[_rid] = round(full_pool_by_id.get(_rid, 0.0) + float(_r.get("amount") or 0), 2)
    except Exception:
        full_pool_by_id = {}

    # Attach the RECEIVED pool top-up + FULL monthly pool share to each seller row.
    _present_ids: set = set()
    for row in raw_rows:
        eid = str(row["employee_id"]) if row.get("employee_id") else None
        if eid:
            _present_ids.add(eid)
            row["pool_topup_owed"] = round(pool_received_by_id.get(eid, 0.0), 2)
            row["full_pool_share"] = round(full_pool_by_id.get(eid, 0.0), 2)

    # Add configured recipients who received a pool share but have NO direct
    # sales row this month (e.g. cashiers / managers) so their share is visible.
    _missing_ids = [eid for eid, amt in pool_received_by_id.items() if amt > 0 and eid not in _present_ids]
    if _missing_ids:
        async for u in db.users.find(
            {"employee_id": {"$in": _missing_ids}},
            {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1},
        ):
            _eid = str(u.get("employee_id"))
            raw_rows.append({
                "employee_id": u.get("employee_id"),
                "name": u.get("name") or _eid,
                "branch": _nb_pool(u.get("branch_id") or "") or (u.get("branch_id") or ""),
                "cross_branch": [],
                "total_sales": 0.0,
                "total_gp": 0.0,
                "achievement_pct": 0.0,
                "total_pieces": 0,
                "total_bills": 0,
                "pieces_incentive": 0.0,
                "direct_now": 0.0,
                "direct_before_fix": 0.0,
                "topup_owed": 0.0,
                "pool_topup_owed": round(pool_received_by_id.get(_eid, 0.0), 2),
                "target_amount": 0.0,
                "target_metric": "none",
                "full_pool_share": round(full_pool_by_id.get(_eid, 0.0), 2),
            })

    # Keep rows with a direct top-up at/above the threshold OR a pool share.
    # pt.360 — books closed through <month>: everything up to that month is fully paid → owed columns read nil.
    # pt.361 — Finance / HR / 007 / SuperAdmin may still see the closed-month ledger (Paid · Recalculated · Difference).
    from helpers.incentive_books import closed_info
    from helpers.incentive_ledger import can_view_ledger, ledger_rows, ledger_totals, settled_topups
    books_closed = await closed_info(year, month)
    ledger_out = None
    if books_closed and ledger and (employee_id is None or await can_view_ledger(employee_id)):
        _rows = ledger_rows(raw_rows, await settled_topups(year, month))
        ledger_out = {"rows": _rows, "totals": ledger_totals(_rows)}
    salespeople: list[dict] = []
    hidden: list[dict] = []  # pt.450 — people with sales this month but no top-up, with the reason (so nobody looks "missing")
    total_topup = 0.0
    total_pool_topup = 0.0
    for row in raw_rows:
        if books_closed:
            continue
        if row["topup_owed"] < min_topup_aed and row["pool_topup_owed"] <= 0:
            if row.get("total_bills") or row.get("total_sales"):
                floor = row.get("min_eligibility_pct") or 0
                if not row.get("eligible", True):
                    reason = f"{row['achievement_pct']:.0f}% of target — below the {floor:.0f}% incentive floor, so no incentive and no top-up this month"
                elif not row.get("total_pieces"):
                    reason = "no pieces credited this month"
                else:
                    reason = "pieces top-up is nil"
                hidden.append({"name": row["name"], "employee_id": row.get("employee_id"), "branch": row["branch"], "achievement_pct": row["achievement_pct"],
                               "total_pieces": row["total_pieces"], "total_sales": row["total_sales"], "eligible": row.get("eligible", True), "min_eligibility_pct": floor, "reason": reason})
            continue
        total_topup += row["topup_owed"]
        total_pool_topup += row["pool_topup_owed"]
        salespeople.append(row)
    hidden.sort(key=lambda x: (x["branch"], -(x["total_sales"] or 0)))

    # Sort by direct top-up desc, then pool share (pool-only recipients trail).
    salespeople.sort(key=lambda x: (x["topup_owed"], x["pool_topup_owed"]), reverse=True)
    return {
        "year": year,
        "month": month,
        "branch": branch,
        "pool_pct": pool_pct,
        "direct_share_pct": round(direct_pct * 100, 2),
        "books_closed": books_closed,
        "ledger": bool(ledger_out),
        "ledger_rows": ledger_out["rows"] if ledger_out else [],
        "ledger_totals": ledger_out["totals"] if ledger_out else None,
        "salespeople": salespeople,
        "hidden": hidden,
        "summary": {
            "salespeople_count": len(salespeople),
            "total_topup_owed": round(total_topup, 2),
            "total_pool_topup_owed": round(total_pool_topup, 2),
            "total_pieces_credited": sum(s["total_pieces"] for s in salespeople),
            "under_review_bills": sum(v["count"] for v in _ur_map.values()),
            "under_review_gp": round(sum(v["excluded_gp"] for v in _ur_map.values()), 2),
        },
    }


# ============================================================================
# /incentive-audit/notify — fan-out retroactive top-up notifications
# ============================================================================
# Companion to /incentive-audit. Re-runs the same audit to find salespeople
# owed retroactive top-up for the given (year, month), then for each affected
# employee:
#   1. Drops an in-app notification into the Notification Center
#   2. Sends an Expo push (best-effort — silently skipped if no token)
#   3. Logs to `incentive_topup_notifications` so repeated calls are idempotent
#
# Authorisation: only director / coo / md / chairman / hr / superadmin can
# trigger this. The same roles that already see the Audit page.
@router.post("/incentive-audit/notify")
async def notify_underpaid_employees(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: str | None = Query(None),
    min_topup_aed: float = Query(1.0, ge=0),
    notified_by: str = Query(..., description="Caller's employee_id"),
    dry_run: bool = Query(False, description="Preview without sending"),
):
    """Notify each salesperson with an outstanding incentive top-up.

    Idempotent — calling twice for the same (employee_id, year, month)
    only sends the notification once. Returns counts so HR can sanity-check
    the rollout before/after a real send.
    """
    # ---- 1. AuthZ ---------------------------------------------------------
    actor = await db.users.find_one(
        {"employee_id": notified_by},
        {"_id": 0, "role": 1, "name": 1},
    )
    if not actor:
        raise HTTPException(status_code=404, detail=f"Caller {notified_by} not found")
    actor_role = (actor.get("role") or "").lower()
    allowed_roles = {"director", "coo", "md", "chairman", "hr", "superadmin"}
    if actor_role not in allowed_roles:
        raise HTTPException(
            status_code=403,
            detail=f"Role '{actor_role}' not permitted to notify underpaid employees. "
                   f"Required: {sorted(allowed_roles)}"
        )

    # ---- 2. Reuse the audit endpoint to get the list ----------------------
    from helpers.incentive_books import closed_info
    _closed = await closed_info(year, month)
    if _closed:
        raise HTTPException(status_code=400, detail=f"Books are closed through {_closed['through_label']} — {_closed['message']} No top-up notifications can be sent for this month.")
    audit = await incentive_audit(
        year=year, month=month, branch=branch, min_topup_aed=min_topup_aed,
        employee_id=None,
    )
    candidates = audit.get("salespeople") or []
    # Notify is about the DIRECT retroactive top-up only — exclude pool-only
    # recipient rows (direct top-up 0) that the audit now surfaces.
    candidates = [c for c in candidates if float(c.get("topup_owed") or 0) >= max(min_topup_aed, 0.01)]

    if not candidates:
        return {
            "year": year, "month": month, "branch": branch,
            "dry_run": dry_run,
            "matched_count": 0,
            "notified_count": 0,
            "push_sent_count": 0,
            "skipped_already_notified": 0,
            "skipped_no_employee_id": 0,
            "total_topup_aed": 0.0,
            "details": [],
        }

    # ---- 3. Fan-out -------------------------------------------------------
    from helpers.notifications import create_notification
    from routes.push_service import send_push_to_employees

    NOTIF_LOG_COL = "incentive_topup_notifications"
    matched_count = len(candidates)
    notified_count = 0
    push_sent_count = 0
    skipped_already = 0
    skipped_no_id = 0
    total_topup_paid_out = 0.0
    details: list[dict] = []

    month_label = datetime(year, month, 1).strftime("%B %Y")

    for sp in candidates:
        emp_id = sp.get("employee_id")
        topup = float(sp.get("topup_owed") or 0)
        pieces = int(sp.get("total_pieces") or 0)
        name = sp.get("name") or "(unknown)"

        if not emp_id:
            skipped_no_id += 1
            details.append({
                "name": name, "employee_id": None, "topup_owed": topup,
                "status": "skipped_no_employee_id",
            })
            continue

        # Idempotency — bail if we've already notified this person for the
        # same period.
        existing = await db[NOTIF_LOG_COL].find_one(
            {"employee_id": emp_id, "year": year, "month": month},
            {"_id": 0, "sent_at": 1},
        )
        if existing:
            skipped_already += 1
            details.append({
                "name": name, "employee_id": emp_id, "topup_owed": topup,
                "status": "skipped_already_notified",
                "previously_sent_at": existing.get("sent_at"),
            })
            continue

        title = f"Incentive top-up: AED {topup:.2f} owed"
        # Friendly first name (drops surnames so notification reads naturally).
        first_name = name.split()[0].title() if name else ""
        body = (
            f"Hi {first_name}, you're owed an extra AED {topup:.2f} for "
            f"{month_label} — {pieces} piece(s) were left out of your "
            f"incentive due to a calculation bug. Payroll will top this up."
        )

        if dry_run:
            details.append({
                "name": name, "employee_id": emp_id, "topup_owed": topup,
                "status": "would_notify",
                "title": title, "body": body,
            })
            continue

        # In-app notification (always fires — even if Expo token absent).
        try:
            await create_notification(
                title=title,
                message=body,
                notification_type="incentive_topup",
                recipient_employee_id=emp_id,
                reference_type="incentive_audit",
                reference_id=f"{year}-{month:02d}",
            )
            notified_count += 1
        except Exception as e:
            logger.warning(f"In-app notification failed for {emp_id}: {e}")

        # Expo push (best-effort — many employees may not have a token).
        try:
            push_result = await send_push_to_employees(
                employee_ids=[emp_id],
                title=title,
                body=body,
                data={
                    "type": "incentive_topup",
                    "year": year,
                    "month": month,
                    "topup_owed": topup,
                },
            )
            if push_result.get("success") and push_result.get("sent", 0) > 0:
                push_sent_count += push_result["sent"]
        except Exception as e:
            logger.warning(f"Push notification failed for {emp_id}: {e}")

        # Audit log entry (one per recipient, one per period).
        await db[NOTIF_LOG_COL].insert_one({
            "employee_id": emp_id,
            "name": name,
            "year": year,
            "month": month,
            "branch": sp.get("branch"),
            "topup_owed": topup,
            "pieces": pieces,
            "achievement_pct": sp.get("achievement_pct"),
            "sent_at": datetime.now(timezone.utc).isoformat(),
            "sent_by": notified_by,
            "sent_by_name": actor.get("name"),
            "sent_by_role": actor_role,
        })
        total_topup_paid_out += topup
        details.append({
            "name": name, "employee_id": emp_id, "topup_owed": topup,
            "status": "notified",
        })

    return {
        "year": year, "month": month, "branch": branch,
        "dry_run": dry_run,
        "matched_count": matched_count,
        "notified_count": notified_count,
        "push_sent_count": push_sent_count,
        "skipped_already_notified": skipped_already,
        "skipped_no_employee_id": skipped_no_id,
        "total_topup_aed": round(total_topup_paid_out, 2),
        "details": details,
    }


# ----------------------------------------------------------------------------
# /incentive-audit/notification-status — quick health check for the UI
@router.get("/incentive-audit/notification-status")
async def notification_status(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
):
    """Return the count of salespeople already notified for the given period
    so the UI can disable the button (or show a 'Resend' link) appropriately."""
    cnt = await db["incentive_topup_notifications"].count_documents(
        {"year": year, "month": month}
    )
    last = await db["incentive_topup_notifications"].find_one(
        {"year": year, "month": month},
        {"_id": 0, "sent_at": 1, "sent_by_name": 1},
        sort=[("sent_at", -1)],
    )
    return {
        "year": year, "month": month,
        "already_notified_count": cnt,
        "last_sent_at": (last or {}).get("sent_at"),
        "last_sent_by": (last or {}).get("sent_by_name"),
    }


# ============================================================================
# /sales-dashboard/top-salespeople — cross-branch leaderboard
# ============================================================================
# Powers the "Top Salespeople (Company-wide)" mobile page. Returns the top N
# salespeople ranked by sales / GP / pieces / bills over a date window, with
# branch tagging so leadership can see the company-wide leaderboard at a
# glance. Reuses the same SAFE_GP_EXPR + sales_invoices schema as every
# other dashboard so the numbers stay consistent.
@router.get("/top-salespeople")
async def top_salespeople_leaderboard(
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None, ge=0, le=12),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    sort_by: str = Query("gp", description="gp | sales | pieces | bills — default GP because the company optimises for profitability"),
    limit: int = Query(10, ge=1, le=200),
    branch: Optional[str] = Query(None, description="Optional single-branch filter"),
    employee_id: Optional[str] = Query(None, description="Viewer — scopes the leaderboard to their branch(es); HQ roles see all"),
):
    """Top N salespeople across all branches over a date window.

    Date resolution mirrors the branch-performance endpoint:
      • explicit start_date + end_date wins
      • else year + (month>0) → single month
      • else year alone → full year
      • else current month
    """
    now = datetime.utcnow()
    if start_date and end_date:
        sd = start_date[:10]
        ed = end_date[:10]
    elif year and month and month > 0:
        sd = f"{year}-{month:02d}-01"
        ed = f"{year}-{month:02d}-31"
    elif year:
        sd = f"{year}-01-01"
        ed = f"{year}-12-31"
    else:
        y = now.year
        m = now.month
        sd = f"{y}-{m:02d}-01"
        ed = f"{y}-{m:02d}-31"

    _inc_gp = await incentive_gp_expr(sd, ed)

    sort_field_map = {
        "sales":  "total_sales",
        "gp":     "total_gp",
        "pieces": "total_pieces",
        "bills":  "total_bills",
    }
    sort_field = sort_field_map.get(sort_by, "total_sales")

    match: dict = {"date": {"$gte": sd, "$lte": ed}}
    if branch:
        match["branch"] = branch.upper()

    # Branch scoping by VIEWER (privacy): a manager/director only sees their own
    # branch(es); HQ roles (None) see everything. Without this every viewer saw
    # every branch's salespeople in the leaderboard.
    if employee_id:
        from helpers.branch_scope import get_user_allowed_branches, branch_match_regex, normalize_branch
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            if not allowed:
                return {"date_from": sd, "date_to": ed, "sort_by": sort_by,
                        "branch_filter": branch, "count": 0, "results": []}
            if branch:
                if normalize_branch(branch) not in set(allowed):
                    return {"date_from": sd, "date_to": ed, "sort_by": sort_by,
                            "branch_filter": branch, "count": 0, "results": []}
            else:
                match["$or"] = [{"branch": branch_match_regex(b)} for b in allowed]

    pipe = [
        {"$match": match},
        {"$addFields": {"_row_gp": _inc_gp}},
        {"$group": {
            "_id": {
                "name": {"$ifNull": ["$sales_person", "Unknown"]},
                "emp_id": {"$ifNull": ["$sales_person_id", None]},
            },
            "total_sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
            "total_gp": {"$sum": "$_row_gp"},
            "total_pieces": {"$sum": {"$ifNull": ["$pcs", 0]}},
            "total_bills": {"$sum": 1},  # one row ≈ one line item; close enough for ranking
            "branches": {"$addToSet": "$branch"},
        }},
        {"$match": {sort_field: {"$gt": 0}}},
        {"$sort": {sort_field: -1}},
        {"$limit": limit},
    ]
    rows = await db["sales_invoices"].aggregate(pipe).to_list(None)

    # v213.232 — per-branch tally (over the SAME match) keyed by salesperson name,
    # so the PDF can show a cross-branch "also rang N @ X" note for transferred
    # sellers. Uses the same line-item count as the leaderboard's Bills column.
    by_branch_pipe = [
        {"$match": match},
        {"$group": {
            "_id": {"name": {"$ifNull": ["$sales_person", "Unknown"]}, "branch": "$branch"},
            "bills": {"$sum": 1},
            "sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
        }},
    ]
    _bb_rows = await db["sales_invoices"].aggregate(by_branch_pipe).to_list(None)
    name_branch_tally: dict = {}
    for _r in _bb_rows:
        _nm = (_r["_id"].get("name") or "").strip().upper()
        _br = _r["_id"].get("branch")
        if not _nm or not _br:
            continue
        name_branch_tally.setdefault(_nm, {})[_br] = {
            "bills": _r.get("bills", 0), "sales": _r.get("sales", 0) or 0,
        }

    # Enrich with primary branch (most-frequent), employee_id lookup.
    user_docs = await db.users.find(
        {"is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "designation": 1},
    ).to_list(None)
    name_to_user = {(u.get("name") or "").upper(): u for u in user_docs}

    # v213.232 — resolve each salesperson's branch from their CURRENT
    # Employee-Management home branch (users.branch_id) — the same source of
    # truth Performance Review uses — instead of an ARBITRARY element of the
    # invoice-branch set ($addToSet is unordered). Fixes transferred sellers
    # (e.g. RAMSAD HAMDAN->MUSAFFAH) showing under a stale till branch in the
    # Top Salespeople PDF. Falls back to the till branch for sales-only names.
    from helpers.branch_attribution import build_branch_override_map
    from helpers.branch_scope import normalize_branch as _nb_lb
    home_map = await build_branch_override_map(db)
    home_norm = {" ".join(k.split()): v for k, v in home_map.items()}

    leaderboard = []
    for rank, row in enumerate(rows, start=1):
        sp_name = (row["_id"].get("name") or "").strip()
        emp_id_from_invoice = row["_id"].get("emp_id")
        user_match = name_to_user.get(sp_name.upper(), {})
        total_sales = round(row.get("total_sales") or 0, 2)
        total_gp = round(row.get("total_gp") or 0, 2)
        _raw_nm = sp_name.upper()
        _home_br = (home_map.get(_raw_nm) or home_norm.get(" ".join(_raw_nm.split()))
                    or user_match.get("branch_id"))
        _primary_branch = _nb_lb(_home_br) if _home_br else (row.get("branches") or [None])[0]
        # v213.232 — cross-branch ("transfer") note: bills rung outside the home
        # branch this period. Only for known employees; empty otherwise.
        _xb = []
        if _home_br:
            for _b2, _v2 in (name_branch_tally.get(_raw_nm) or {}).items():
                if _nb_lb(_b2) != _primary_branch and _v2.get("bills"):
                    _xb.append({"branch": _nb_lb(_b2), "bills": _v2["bills"], "amount": round(_v2.get("sales", 0), 2)})
            _xb.sort(key=lambda x: (-x["bills"], -x["amount"]))
        leaderboard.append({
            "rank": rank,
            "employee_id": emp_id_from_invoice or user_match.get("employee_id") or "",
            "name": sp_name or user_match.get("name") or "Unknown",
            "designation": user_match.get("designation") or "",
            "primary_branch": _primary_branch,
            "cross_branch": _xb,
            "branches": [b for b in (row.get("branches") or []) if b],
            "total_sales": total_sales,
            "total_gp": total_gp,
            "gp_pct": round((total_gp / total_sales) * 100, 2) if total_sales > 0 else 0.0,
            "total_pieces": int(row.get("total_pieces") or 0),
            "total_bills": int(row.get("total_bills") or 0),
        })

    return {
        "date_from": sd,
        "date_to": ed,
        "sort_by": sort_by,
        "branch_filter": branch,
        "count": len(leaderboard),
        "results": leaderboard,
    }


# ============================================================================
# /v2/export-report-async — "Email me when ready" flow
# ============================================================================
# Kills the recurring "Download failed. Please try again." class of bugs that
# plagues us on Render's free tier (hard 30s request timeout, even with our
# lite mode). User clicks "Email me", we return HTTP 202 immediately with a
# job_id, then a background asyncio task generates the PDF/Excel using the
# same _generate_pdf / _generate_excel helpers and emails it as an
# attachment using the SMTP credentials already wired up in email_service.

