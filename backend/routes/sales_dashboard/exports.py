# ruff: noqa: F403, F405
"""Excel/PDF report builders + export endpoints endpoints — extracted verbatim from the former
routes/sales_dashboard.py (package split, v213.117). Logic unchanged;
shared names (router, constants, helpers, imports) come from `.core`."""
from .core import *  # noqa: F401,F403
from .dashboard import get_dashboard_v2, get_targets_vs_actuals  # noqa: F401
from .periodicity import (  # noqa: F401
    _salesperson_periodicity_breakdown,
    _salesperson_slow_pace_bottom5,
    _gmd_making_pct_4w_trend,
    _category_periodicity_breakdown,
)
from .incentive import incentive_audit, top_salespeople_leaderboard  # noqa: F401
from reports.pdf_generator import _fmt, _generate_pdf, _cross_branch_note  # noqa: F401


def _month_slices(date_from: str, date_to: str) -> list:
    """[(year, month, slice_from, slice_to, days_in_slice, days_in_month)] for every calendar month the range touches."""
    import calendar as _cal
    from datetime import date as _d
    out = []
    y, m = int(date_from[:4]), int(date_from[5:7])
    ey, em = int(date_to[:4]), int(date_to[5:7])
    while (y, m) <= (ey, em):
        dim = _cal.monthrange(y, m)[1]
        s_from = max(date_from, f"{y:04d}-{m:02d}-01")
        s_to = min(date_to, f"{y:04d}-{m:02d}-{dim:02d}")
        days = (_d.fromisoformat(s_to) - _d.fromisoformat(s_from)).days + 1
        out.append((y, m, s_from, s_to, max(days, 0), dim))
        m += 1
        if m == 13:
            m, y = 1, y + 1
    return out


async def _apply_multi_month_period(targets_data: dict, date_from: str, date_to: str, ty: int, tm: int,
                                    employee_id, filter_fn, btc) -> dict:
    """pt.453 — install `dtd` (whole range: actual = every day; target = Σ each month's target × its own days in
    the range / days in that month) on totals + every branch row, and make `mtd` the natural month of date_to.
    A month slice with no sales yet still contributes its pro-rated target (actual 0) — never another month's data."""
    import asyncio as _aio
    from datetime import date as _d
    from routes.reports import _normalize_branch_name as _nbn

    slices = _month_slices(date_from, date_to)
    results = await _aio.gather(
        *[btc(year=y, month=m, employee_id=employee_id, date_from=sf, date_to=st) for y, m, sf, st, _, _ in slices],
        return_exceptions=True,
    )
    natural = await btc(year=ty, month=tm, employee_id=employee_id)
    if filter_fn:
        natural = filter_fn(natural)
        results = [filter_fn(r) if isinstance(r, dict) else r for r in results]

    def _zero():
        return {"sales": {"actual": 0.0, "target": 0.0}, "gp": {"actual": 0.0, "target": 0.0}}

    def _acc(dst, blk, actual=True):
        for k in ("sales", "gp"):
            src = (blk or {}).get(k) or {}
            dst[k]["target"] += float(src.get("target") or 0)
            if actual:
                dst[k]["actual"] += float(src.get("actual") or 0)

    def _finish(blk):
        for k in ("sales", "gp"):
            a, t = blk[k]["actual"], blk[k]["target"]
            pct = round(a / t * 100, 1) if t > 0 else 0.0
            blk[k] = {"actual": round(a, 2), "target": round(t, 2), "achievement_pct": pct,
                      "tier": "green" if pct >= 95 else ("amber" if pct >= 70 else "red")}
        return blk

    scope_upper = {str(b.get("branch") or "").upper() for b in (targets_data.get("branches") or [])}
    tot = _zero()
    per_branch: dict = {}
    days_note = []
    for (y, m, sf, st, days, dim), res in zip(slices, results):
        if days <= 0:
            continue
        days_note.append({"year": y, "month": m, "days": days, "days_in_month": dim,
                          "label": f"{_d(y, m, 1).strftime('%b %Y')}"})
        if isinstance(res, dict) and not res.get("mtd_fallback"):
            _acc(tot, (res.get("totals") or {}).get("mtd"))
            for br in res.get("branches") or []:
                key = str(br.get("branch") or "").upper()
                _acc(per_branch.setdefault(key, _zero()), br.get("mtd"))
            continue
        # no sales in this slice (month not uploaded yet) → pro-rate the month's targets by hand, actual stays 0
        by_metric: dict = {"sales": {}, "gp": {}}
        async for t in db.branch_monthly_targets.find(
            {"year": y, "month": m, "metric": {"$in": ["sales", "gp"]}, "category": {"$ne": "__rollup__"}},
            {"_id": 0, "branch": 1, "metric": 1, "amount": 1},
        ):
            b = _nbn(t.get("branch"))
            by_metric[t["metric"]][b] = by_metric[t["metric"]].get(b, 0.0) + float(t.get("amount") or 0) * days / dim
        for metric in ("sales", "gp"):
            for b, amt in by_metric[metric].items():
                key = str(b).upper()
                if scope_upper and key not in scope_upper:
                    continue
                per_branch.setdefault(key, _zero())[metric]["target"] += amt
                tot[metric]["target"] += amt

    label = f"{date_from} → {date_to}"  # date-fmt-ok — internal ISO key; the PDF footnote prints it as dd/mm/yyyy
    total_days = sum(d["days"] for d in days_note)
    totals = targets_data.setdefault("totals", {})
    totals["dtd"] = _finish(tot)
    totals["dtd_label"] = label
    totals["dtd_days"] = {"total": total_days, "months": days_note}
    nat_tot = (natural or {}).get("totals") or {}
    totals["mtd_label"] = (natural or {}).get("mtd_month_label") or ""
    if nat_tot.get("mtd"):
        totals["mtd"] = nat_tot["mtd"]
    if nat_tot.get("ytd"):
        totals["ytd"] = nat_tot["ytd"]
    nat_by_key = {str(nb.get("branch") or "").upper(): nb for nb in (natural or {}).get("branches") or []}
    seen = set()
    for br in targets_data.get("branches") or []:
        key = str(br.get("branch") or "").upper()
        seen.add(key)
        br["dtd"] = _finish(per_branch.get(key) or _zero())
        br["dtd_label"] = label
        nb = nat_by_key.get(key)
        if nb and nb.get("mtd"):
            br["mtd"] = nb["mtd"]
        if nb and nb.get("ytd"):
            br["ytd"] = nb["ytd"]
    for key, blk in per_branch.items():
        if key in seen or (scope_upper and key not in scope_upper):
            continue
        nb = nat_by_key.get(key) or {}
        targets_data.setdefault("branches", []).append({
            "branch": key.lower(), "dtd": _finish(blk), "dtd_label": label,
            "mtd": nb.get("mtd") or _zero(), "ytd": nb.get("ytd") or _zero(), "categories": nb.get("categories") or [],
        })
    return targets_data


@router.post("/v2/export-report")
async def export_sales_report(
    employee_id: str = Query(...),
    format: str = Query("pdf", description="pdf or excel"),
    lite: bool = Query(False, description="Skip 6-month target history for fast generation (Render free-tier 30s timeout)"),
    body: dict = Body(...),
):
    """
    Generate a PDF or Excel report of the Sales KPI summary + purity breakdown.
    Requires 'export' permission for sales_dashboard module.
    """
    from helpers.permissions import verify_sales_export
    has_perm = await verify_sales_export(employee_id)
    if not has_perm:
        raise HTTPException(status_code=403, detail="Export permission required for Sales Dashboard")
    
    kpi = body.get("kpi", {})
    period_info = body.get("period_info", {})
    branches = body.get("branch_breakdown", [])
    salespeople = body.get("salespeople", [])
    branch_gold_purity = body.get("branch_gold_purity", {})
    branch_studded_articles = body.get("branch_studded_articles", {})

    # Defensive normalisation — the frontend can occasionally send these
    # as null/list/wrong-type if the dashboard state is in a transient
    # state when Download is clicked. Without these guards the PDF
    # generator crashed with `'list' object has no attribute 'get'`
    # which surfaced as the user's "Download failed" toast on production.
    if not isinstance(kpi, dict): kpi = {}
    if not isinstance(period_info, dict): period_info = {}
    if not isinstance(branches, list): branches = []
    if not isinstance(salespeople, list): salespeople = []
    if not isinstance(branch_gold_purity, dict): branch_gold_purity = {}
    if not isinstance(branch_studded_articles, dict): branch_studded_articles = {}

    # Clamp date_to so "Year 2025" selection doesn't show 20/04/2026:
    # - Past year: show through 31/12 of that year
    # - Current year: cap at min(last_data_date, 31/12)
    # Also defensively clamp month / custom periods to last_data_date when present
    # (catches frontend bugs like hardcoded month-end day).
    try:
        from datetime import datetime as _dt
        from calendar import monthrange as _monthrange
        p_type = (period_info.get("period") or "").lower()
        label = (period_info.get("label") or "").strip()
        last_dd = period_info.get("last_data_date") or ""

        sel_year = None
        if label and label.isdigit() and len(label) == 4:
            sel_year = int(label)
        elif period_info.get("date_from") and len(period_info["date_from"]) >= 4:
            sel_year = int(period_info["date_from"][:4])

        if p_type == "year" and sel_year:
            current_year = _dt.utcnow().year
            year_end = f"{sel_year:04d}-12-31"
            if sel_year < current_year:
                period_info["date_to"] = year_end
            else:
                if last_dd and last_dd <= year_end:
                    period_info["date_to"] = last_dd
                else:
                    period_info["date_to"] = year_end if not last_dd else min(last_dd, year_end)

        elif p_type == "month":
            # Compute true last day of selected month and cap at last_data_date
            df = period_info.get("date_from") or ""
            if len(df) >= 7:
                y, m = int(df[:4]), int(df[5:7])
                _last = _monthrange(y, m)[1]
                month_end = f"{y:04d}-{m:02d}-{_last:02d}"
                period_info["date_to"] = (
                    last_dd if (last_dd and last_dd <= month_end) else month_end
                )

        elif p_type == "custom":
            # Custom: never let date_to exceed last_data_date when provided
            if last_dd and period_info.get("date_to") and period_info["date_to"] > last_dd:
                period_info["date_to"] = last_dd
    except Exception as _ce:
        logger.warning(f"export-report: date_to clamp failed: {_ce}")

    # Build name -> employee_id mapping so reports can show employee code
    name_to_code: dict = {}
    try:
        async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "first_name": 1, "last_name": 1}):
            eid = u.get("employee_id", "")
            if not eid:
                continue
            n = (u.get("name") or "").strip().upper()
            if n:
                name_to_code[n] = eid
            # Fallback keys: first + last, or just first
            fn = (u.get("first_name") or "").strip().upper()
            ln = (u.get("last_name") or "").strip().upper()
            if fn and ln:
                key = f"{fn} {ln}".strip()
                name_to_code.setdefault(key, eid)
            if fn:
                name_to_code.setdefault(fn, eid)
    except Exception as _e:
        logger.warning(f"export-report: failed to build name->emp_id map: {_e}")

    # v213.104: also map the SALES-DATA names → employee code via the robust
    # resolver (exact + admin alias + safe auto-match) so the report shows a
    # code even when the sales name differs from the employee name (e.g.
    # "NITHYALAKSHMI M" → "NITHYALAKSHMI MUPPIDATHI").
    try:
        from helpers.salesperson_match import resolve_salesperson_codes, normalize_person_name
        _sales_names = await db.sales_invoices.distinct("sales_person")
        _resolved = await resolve_salesperson_codes(db, [s for s in _sales_names if s and str(s).strip()])
        for _sp, _info in _resolved.items():
            if _info.get("code"):
                name_to_code[normalize_person_name(_sp)] = _info["code"]
                name_to_code[str(_sp).strip().upper()] = _info["code"]
    except Exception as _e:
        logger.warning(f"export-report: salesperson resolver failed: {_e}")

    # Build last-6-months sales trend for the sparkline on the cover page
    monthly_trend: list = []
    try:
        from datetime import date as _date
        # Anchor: use report's date_to if available, else today
        end_s = period_info.get("date_to") if isinstance(period_info, dict) else None
        if end_s and isinstance(end_s, str) and len(end_s) >= 7:
            y, m = int(end_s[0:4]), int(end_s[5:7])
        else:
            today = _date.today()
            y, m = today.year, today.month
        # Build list of last 6 (year, month) pairs inclusive of (y,m)
        months = []
        yy, mm = y, m
        for _ in range(6):
            months.append((yy, mm))
            mm -= 1
            if mm == 0:
                mm = 12
                yy -= 1
        months.reverse()
        # Aggregate monthly totals (match by date prefix YYYY-MM)
        from_prefix = f"{months[0][0]:04d}-{months[0][1]:02d}"
        to_prefix = f"{months[-1][0]:04d}-{months[-1][1]:02d}"
        # v213.38 (20/05/2026): the trend pipeline previously ignored the
        # user's branch + article filters, so a HAMDAN-only PDF showed the
        # full-group 6-month curve (user-reported regression on the cover
        # sparkline). Now we mirror the same filters the dashboard
        # aggregation already applied — read from `period_info` which the
        # /v2/export-report-direct caller populated. Each branch name is
        # expanded through `get_all_variants(...)` so DB rows tagged as
        # "HAMDAN BRANCH", "HAMDAN B", etc. are still matched (same rule
        # the rest of the dashboard uses everywhere else).
        trend_match: dict = {"date": {"$gte": from_prefix + "-01", "$lte": to_prefix + "-31"}}
        try:
            sel_branches = period_info.get("branches_selected") if isinstance(period_info, dict) else None
            if isinstance(sel_branches, list) and sel_branches:
                expanded_b: set = set()
                for bn in sel_branches:
                    if not bn:
                        continue
                    expanded_b.update(get_all_variants(str(bn).strip().upper()))
                if expanded_b:
                    trend_match["branch"] = {"$in": list(expanded_b)}
        except Exception as _bf:
            logger.warning(f"export-report: monthly trend branch filter failed, falling back to all branches: {_bf}")
        try:
            sel_articles = period_info.get("articles_selected") if isinstance(period_info, dict) else None
            if isinstance(sel_articles, list) and sel_articles:
                trend_match["article_type"] = {"$in": [str(a).strip().upper() for a in sel_articles if a]}
        except Exception as _af:
            logger.warning(f"export-report: monthly trend article filter failed: {_af}")
        pipeline = [
            {"$match": trend_match},
            {"$group": {"_id": {"$substr": ["$date", 0, 7]}, "total": {"$sum": "$net_amount"}}},
        ]
        agg = {}
        async for row in db[SALES_COL].aggregate(pipeline):
            agg[row["_id"]] = row.get("total", 0) or 0
        for (yy, mm) in months:
            key = f"{yy:04d}-{mm:02d}"
            label = _date(yy, mm, 1).strftime("%b %y")
            monthly_trend.append({"label": label, "value": float(agg.get(key, 0) or 0)})
    except Exception as _te:
        logger.warning(f"export-report: failed to build monthly trend: {_te}")
        monthly_trend = []

    # v213.39 (20/05/2026): when the user has actually filtered the
    # dashboard (branch picker or article picker), also compute the
    # WHOLE-COMPANY trend for the same 6-month window so the PDF cover
    # can render both lines and let the director see their slice against
    # the group benchmark. Skipped (None) when no filter is active —
    # avoids running a second aggregation that would just duplicate the
    # main `monthly_trend`. Skipped in `lite=True` mode for the same
    # latency-budget reason that lite drops the target history.
    monthly_trend_group: list | None = None
    try:
        # v213.39: a filter is "active" iff the caller passed an explicit
        # branches= or article_type= query param — already captured into
        # `period_info["user_filter_active"]` by export_sales_report_direct.
        # We deliberately avoid inferring this from `branches_selected`
        # length because Director 098's role-scope of HAMDAN-only would
        # otherwise flag every export as filtered and add a pointless
        # second pipeline. Directors who NEVER export the whole-group
        # benchmark shouldn't pay for that compute.
        filter_active = bool(period_info.get("user_filter_active")) if isinstance(period_info, dict) else False

        if filter_active and not lite and monthly_trend:
            # Reuse the same `months` window we just computed
            pipeline_g = [
                {"$match": {"date": {"$gte": from_prefix + "-01", "$lte": to_prefix + "-31"}}},
                {"$group": {"_id": {"$substr": ["$date", 0, 7]}, "total": {"$sum": "$net_amount"}}},
            ]
            agg_g = {}
            async for row in db[SALES_COL].aggregate(pipeline_g):
                agg_g[row["_id"]] = row.get("total", 0) or 0
            monthly_trend_group = []
            from datetime import date as _date2
            for (yy, mm) in months:
                key = f"{yy:04d}-{mm:02d}"
                label = _date2(yy, mm, 1).strftime("%b %y")
                monthly_trend_group.append({"label": label, "value": float(agg_g.get(key, 0) or 0)})
    except Exception as _gte:
        logger.warning(f"export-report: failed to build group-benchmark trend (non-fatal): {_gte}")
        monthly_trend_group = None

    # Fetch comprehensive target data (MTD/YTD sales & GP achievement
    # per branch). User explicitly asked for the target section to be
    # included in both PDF and Excel exports.
    targets_data: dict = {}
    target_history: list = []
    try:
        from routes.reports import branch_targets_comprehensive as _btc
        # v213.18 (19/05/2026): BUG FIX — 6-Month Achievement Trend table was
        # building the trend ending at `date_from` (the FIRST month of the
        # selected range) instead of `date_to` (the LAST month). For a
        # custom range 2026-01-01 → 2026-05-18, the user expected the
        # trend to show "Dec 25 → May 26" (5 prior months + current),
        # but it was showing "Aug 25 → Jan 26" because `df` resolved to
        # January (the start) and the backwards-step loop landed on August.
        # Switching anchor to `date_to` makes the trend chronologically
        # align with the reporting period's end, which is what every
        # director intuitively expects.
        dt = period_info.get("date_to") or period_info.get("date_from") or ""
        if len(dt) >= 7:
            ty, tm = int(dt[:4]), int(dt[5:7])
        else:
            from datetime import date as _date
            today = _date.today()
            ty, tm = today.year, today.month

        # `lite=true` skips the 6-month history fetch — gives a ~5x
        # smaller request that finishes inside Render free-tier's 30s
        # proxy timeout. Used as a "Fast PDF" fallback button when the
        # default download is failing on slow hosts.
        #
        # v213.19 (19/05/2026): ADAPTIVE TREND WINDOW. Previously the
        # trend was always exactly 6 months. For short custom ranges
        # (e.g., "1 May → 7 May") that's overkill — directors get 6
        # historical bars where they only need the current month + a
        # few priors for context. For long ranges (e.g., "1 Jan 2025 →
        # 18 May 2026", 17 months) they get an under-sampled view. The
        # window now scales with the range length:
        #   ≤ 1 month range  → 3 months trend
        #   ≤ 3 months range → 6 months trend (default)
        #   ≤ 6 months range → 6 months trend (default)
        #   > 6 months range → 12 months trend
        # Monthly granularity stays the same — Achievement % always
        # compares to monthly targets, so this only changes the WINDOW
        # not the unit.
        def _months_between(a: str, b: str) -> int:
            """Best-effort month-span calculator on `YYYY-MM-DD` strings."""
            try:
                ay, am = int(a[:4]), int(a[5:7])
                by, bm = int(b[:4]), int(b[5:7])
                return abs((by - ay) * 12 + (bm - am)) + 1
            except Exception:
                return 6
        _df_for_span = period_info.get("date_from") or ""
        _dt_for_span = period_info.get("date_to") or ""
        if _df_for_span and _dt_for_span:
            span_months = _months_between(_df_for_span, _dt_for_span)
        else:
            span_months = 6
        if lite:
            history_months = 1
        elif span_months <= 1:
            history_months = 3
        elif span_months <= 6:
            history_months = 6
        else:
            history_months = 12
        import asyncio as _aio
        hist_months = []
        _y, _m = ty, tm
        for _ in range(history_months):
            hist_months.append((_y, _m))
            _m -= 1
            if _m == 0:
                _m, _y = 12, _y - 1

        # v210 (15/05/2026): pass the report's actual date range to the
        # /branch-targets/comprehensive call so "Sales Actual" + "GP Actual"
        # in the PDF Targets table reflect the SAME period as the rest of
        # the report. Previously the export ignored date_from / date_to and
        # always pulled full-month MTD — so a Karama-only 1-13 May report
        # showed AED 1,509,470 in the header KPI tile but AED 6,589,032 in
        # the Targets table, which the user (correctly) called a discrepancy.
        # Only the FIRST (current) history month inherits the range — older
        # months still use their natural full-month MTD/YTD.
        _df = period_info.get("date_from") or ""
        _dt_ = period_info.get("date_to") or ""
        # v213.74 — Initialize early so it's always defined regardless of
        # which branch sets it later (PDF / excel / failed try block).
        salesperson_periodicity: list = []
        category_periodicity: list = []
        coros = []
        for idx, (hy, hm) in enumerate(hist_months):
            if idx == 0 and _df and _dt_:
                coros.append(_btc(year=hy, month=hm, employee_id=employee_id,
                                  date_from=_df, date_to=_dt_))
            else:
                coros.append(_btc(year=hy, month=hm, employee_id=employee_id))
        results = await _aio.gather(*coros, return_exceptions=True)
        for (hy, hm), res in zip(hist_months, results):
            if isinstance(res, Exception):
                continue
            target_history.append({
                "year": hy,
                "month": hm,
                "data": res,
            })

        # v209 (15/05/2026): /branch-targets/comprehensive doesn't accept a
        # branch filter — it always returns ALL branches and an all-branch
        # total. When the user selected a SINGLE branch on the dashboard
        # the PDF previously still showed every branch in the achievement
        # table AND an MTD target of AED 43.5M (sum of every branch's
        # target) which made the report look completely wrong for that
        # branch. Filter the response in-place to only keep selected
        # branches and recompute totals from the filtered subset.
        selected_branches = {(b or "").upper() for b in (period_info.get("branches_selected") or []) if b}
        if selected_branches:
            def _filter_btc(payload: dict) -> dict:
                branches_list = payload.get("branches") or []
                kept = [b for b in branches_list if (b.get("branch") or "").upper() in selected_branches]
                if not kept:
                    return payload  # No match (defensive — keep raw)
                # Recompute totals.mtd & totals.ytd from the kept rows so
                # the cover-page tile and the "Targets — Sales & GP" table
                # both reflect the branch filter.
                def _agg(window: str) -> dict:
                    sales_a = sum(((b.get(window) or {}).get("sales") or {}).get("actual") or 0 for b in kept)
                    sales_t = sum(((b.get(window) or {}).get("sales") or {}).get("target") or 0 for b in kept)
                    gp_a = sum(((b.get(window) or {}).get("gp") or {}).get("actual") or 0 for b in kept)
                    gp_t = sum(((b.get(window) or {}).get("gp") or {}).get("target") or 0 for b in kept)
                    def _pct(a, t):
                        return round((a / t * 100), 1) if t > 0 else 0
                    def _tier(pct):
                        if pct >= 95: return "green"
                        if pct >= 70: return "amber"
                        return "red"
                    s_pct = _pct(sales_a, sales_t)
                    g_pct = _pct(gp_a, gp_t)
                    return {
                        "sales": {"actual": round(sales_a, 2), "target": round(sales_t, 2),
                                  "achievement_pct": s_pct, "tier": _tier(s_pct)},
                        "gp": {"actual": round(gp_a, 2), "target": round(gp_t, 2),
                               "achievement_pct": g_pct, "tier": _tier(g_pct)},
                    }
                filtered = dict(payload)
                filtered["branches"] = kept
                filtered["totals"] = {"mtd": _agg("mtd"), "ytd": _agg("ytd")}
                return filtered

            target_history = [
                {**h, "data": _filter_btc(h.get("data") or {})}
                for h in target_history
            ]

        targets_data = target_history[0]["data"] if target_history else {}

        # v213.40 (20/05/2026): when the user picked a partial-month range
        # (e.g., a single day or any custom range that doesn't start on the
        # 1st), the Targets table previously labelled the range total as
        # "MTD" — which felt wrong because users naturally expect MTD to
        # mean "1st-of-month → today". Fix: pull a second `_btc` call with
        # NO date overrides → that's the natural-month MTD. Then re-shape
        # `targets_data.totals` so:
        #   • `dtd` = range total (was `mtd`)
        #   • `mtd` = natural-month total (1st → date_to)
        #   • `ytd` = unchanged
        # The PDF then renders DTD as a new top row above MTD.
        # Skipped in `lite` mode — adds one more `_btc` call and the lite
        # path exists precisely to avoid extras under tight 30s budgets.
        if (
            not lite
            and period_info.get("is_partial_month")
            and _df and _dt_
            and targets_data.get("totals", {}).get("mtd")
        ):
            try:
                # Natural-month MTD: same ty/tm as the range, but no date_from/date_to → defaults to 1-of-month → today
                natural_payload = await _btc(year=ty, month=tm, employee_id=employee_id)
                if selected_branches:
                    natural_payload = _filter_btc(natural_payload)
                natural_totals = (natural_payload or {}).get("totals") or {}
                natural_mtd = natural_totals.get("mtd")
                if natural_mtd:
                    # Promote: current `mtd` (range-scoped) → `dtd`
                    # Replace `mtd` with natural-month version
                    targets_data["totals"]["dtd"] = targets_data["totals"]["mtd"]
                    targets_data["totals"]["mtd"] = natural_mtd
                    # Annotate the partial-range label (e.g. "19/05/2026" or
                    # "15/05/2026 → 19/05/2026") so the PDF can show it next
                    # to the DTD row instead of the bare "DTD" code.
                    if _df == _dt_:
                        targets_data["totals"]["dtd_label"] = period_info.get("date_from") or ""
                    else:
                        targets_data["totals"]["dtd_label"] = f"{_df} → {_dt_}"

                # v213.73 — Repeat the same DTD/MTD split for every branch
                # row. Previously only `targets_data.totals` was split, so
                # the per-branch table on the PDF only had MTD+YTD AND the
                # value labelled "MTD" was actually the partial range total
                # (DTD-shaped) — which is exactly what the user noticed:
                # branch-wise MTD looked too small to be 1st-of-month → today.
                natural_branches = (natural_payload or {}).get("branches") or []
                natural_by_key = {}
                for nb in natural_branches:
                    key = (nb.get("branch") or "").strip().upper()
                    if key:
                        natural_by_key[key] = nb
                _dtd_promoted = 0
                for br in (targets_data.get("branches") or []):
                    key = (br.get("branch") or "").strip().upper()
                    nb = natural_by_key.get(key)
                    if not nb or not nb.get("mtd"):
                        continue
                    # Promote range-scoped mtd → dtd, install natural-month
                    # mtd in its place.
                    br["dtd"] = br.get("mtd")
                    br["mtd"] = nb.get("mtd")
                    if _df == _dt_:
                        br["dtd_label"] = period_info.get("date_from") or ""
                    else:
                        br["dtd_label"] = f"{_df} → {_dt_}"
                    _dtd_promoted += 1
                if _dtd_promoted:
                    logger.info(
                        f"[v213.73] Branch-wise DTD/MTD split applied to {_dtd_promoted} branches."
                    )
            except Exception as _dte:
                logger.warning(f"export-report: failed to fetch natural-month MTD (DTD/MTD split skipped, non-fatal): {_dte}")

        # pt.453 — a range that crosses a month boundary (30/10 → 01/11) has no single "MTD": the DTD row is the
        # WHOLE range — actual = every day, target = each month's target pro-rated by ITS OWN days in the range
        # (October × 2/31 + November × 1/30) — summed from one _btc call per month slice; MTD becomes the natural
        # month of date_to; every branch row gets the same split so Leader / Trailing is judged on the period.
        if (
            not lite
            and _df and _dt_
            and _df[:7] != _dt_[:7]
            and targets_data.get("totals", {}).get("mtd")
        ):
            try:
                targets_data = await _apply_multi_month_period(
                    targets_data, _df, _dt_, ty, tm, employee_id,
                    _filter_btc if selected_branches else None, _btc,
                )
            except Exception as _mme:
                logger.warning(f"export-report: multi-month period split failed (non-fatal): {_mme}")
    except Exception as _te:
        logger.warning(f"export-report: failed to fetch target data: {_te}")
        targets_data = {}
        target_history = []

    # pt.389 — Staff targets & schemes by store: the Sales/GP targets GIVEN TO THE SELLERS (Set Targets), summed per
    # store, with their achievement for the selected window, plus the Scheme AED done vs scheme target (pro-rated the
    # same way the app's Target-vs-Actual does). Answers "bring the store total of the staff targets and the schemes
    # done into the PDF".
    staff_targets: dict = {}
    if format == "pdf":
        try:
            _df, _dt = period_info.get("date_from") or "", period_info.get("date_to") or ""
            if len(_df) >= 10 and len(_dt) >= 10:
                _tva = await get_targets_vs_actuals(employee_id=employee_id, year=int(_df[:4]), month=0, branch=None,
                                                    period="custom", from_date=_df, to_date=_dt)
                _sel = {(b or "").upper() for b in (period_info.get("branches_selected") or []) if b}
                _stores: dict = {}
                for it in (_tva.get("items") or []):
                    if it.get("type") != "salesperson":
                        continue
                    br = (it.get("branch") or "Unassigned").upper()
                    if _sel and br not in _sel:
                        continue
                    row = _stores.setdefault(br, {"branch": br, "staff": 0, "staff_with_target": 0, "target": 0.0, "target_full": 0.0, "actual": 0.0,
                                                  "gp_target": 0.0, "gp_target_full": 0.0, "gp_actual": 0.0,
                                                  "scheme_target": 0.0, "scheme_target_full": 0.0, "scheme_actual": 0.0, "scheme_count": 0})
                    row["staff"] += 1
                    if (it.get("target") or 0) > 0 or (it.get("gp_target") or 0) > 0 or (it.get("scheme_target") or 0) > 0:
                        row["staff_with_target"] += 1
                    for k in ("target", "target_full", "actual", "gp_target", "gp_target_full", "gp_actual", "scheme_target", "scheme_target_full", "scheme_actual"):
                        row[k] += float(it.get(k) or 0)
                    row["scheme_count"] += int(it.get("scheme_count") or 0)
                # Scheme Done / count per store = by the scheme's STORE (same as the app's branch cards), not the seller's home branch
                for it in (_tva.get("items") or []):
                    if it.get("type") != "branch":
                        continue
                    br = (it.get("name") or "").upper()
                    if br in _stores:
                        _stores[br]["scheme_actual"] = float(it.get("scheme_actual") or 0)
                        _stores[br]["scheme_count"] = int(it.get("scheme_count") or 0)
                stores = sorted(_stores.values(), key=lambda r: r["branch"])
                tot = {"branch": "ALL STORES", "staff": 0, "staff_with_target": 0, "target": 0.0, "target_full": 0.0, "actual": 0.0, "gp_target": 0.0, "gp_target_full": 0.0,
                       "gp_actual": 0.0, "scheme_target": 0.0, "scheme_target_full": 0.0, "scheme_actual": 0.0, "scheme_count": 0}
                for r in stores:
                    for k in tot:
                        if k != "branch":
                            tot[k] += r[k]
                for r in stores + [tot]:
                    for k in ("target", "target_full", "actual", "gp_target", "gp_target_full", "gp_actual", "scheme_target", "scheme_target_full", "scheme_actual"):
                        r[k] = round(r[k], 2)
                    r["pct"] = round(r["actual"] / r["target"] * 100, 1) if r["target"] else None
                    r["gp_pct"] = round(r["gp_actual"] / r["gp_target"] * 100, 1) if r["gp_target"] else None
                    r["scheme_pct"] = round(r["scheme_actual"] / r["scheme_target"] * 100, 1) if r["scheme_target"] else None
                if stores and (tot["staff_with_target"] or tot["scheme_actual"]):
                    staff_targets = {"stores": stores, "total": tot, "proration": _tva.get("target_proration"), "date_from": _df, "date_to": _dt}
        except Exception as _ste:  # noqa: BLE001
            logger.warning(f"export-report: staff-target/scheme section failed (non-fatal): {_ste}")
            staff_targets = {}

    # v213.74 — Run the per-salesperson DTD/MTD/YTD aggregation for the
    # PDF only (must live OUTSIDE the targets_data try/except so a target-
    # fetch failure doesn't accidentally skip the salesperson section).
    if format == "pdf":
        try:
            if not lite and (period_info.get("is_partial_month") or period_info.get("is_multi_month")):
                # v213.78 — Filter the salesperson DTD/MTD/YTD aggregation
                # by the user's selected branches. Previously this passed
                # `allowed_branches=None` which returned salespeople from
                # every branch even when the user had filtered the report
                # to a single branch (user-reported regression).
                _sp_branches = period_info.get("branches_selected") or None
                if _sp_branches and isinstance(_sp_branches, list) and len(_sp_branches) == 0:
                    _sp_branches = None
                salesperson_periodicity = await _salesperson_periodicity_breakdown(
                    year=ty, month=tm,
                    date_from=period_info.get("date_from"),
                    date_to=period_info.get("date_to"),
                    allowed_branches=_sp_branches,
                )
                category_periodicity = await _category_periodicity_breakdown(
                    year=ty, month=tm,
                    date_from=period_info.get("date_from"),
                    date_to=period_info.get("date_to"),
                )
                logger.info(
                    f"[v213.74] Salesperson DTD/MTD/YTD aggregation produced "
                    f"{len(salesperson_periodicity)} rows."
                )
                logger.info(
                    f"[v213.75] Category DTD/MTD/YTD aggregation produced "
                    f"{len(category_periodicity)} rows."
                )
        except Exception as _spe:
            logger.warning(f"export-report: salesperson DTD/MTD/YTD failed (non-fatal): {_spe}")

    # v213.79 — Bottom-5 slow-pace salespeople. Lowest MTD Sales %
    # (actual_mtd_sales / monthly_sales_target) across the SAME branch
    # scope the report is filtered to. Surfaced on Page 2 right under
    # the Top 5 Performers (Overall) callout so leadership sees both
    # ends of the curve in one glance.
    slow_pace_bottom5: list = []
    if format == "pdf" and not lite:
        try:
            _sp_branches_sp = period_info.get("branches_selected") or None
            if _sp_branches_sp and isinstance(_sp_branches_sp, list) and len(_sp_branches_sp) == 0:
                _sp_branches_sp = None
            slow_pace_bottom5 = await _salesperson_slow_pace_bottom5(
                year=ty, month=tm,
                allowed_branches=_sp_branches_sp,
            )
            logger.info(
                f"[v213.79] Slow-pace bottom-5 produced {len(slow_pace_bottom5)} rows."
            )
        except Exception as _slp:
            logger.warning(f"export-report: slow-pace bottom-5 failed (non-fatal): {_slp}")

    # v213.83 — 4-week Making % trend per branch. Backs the tiny
    # sparkline rendered next to the Making % cell in the per-branch
    # Gold Making Discount table (user-requested in finish-tool reply).
    # Computed per 7-day window ending on the report's date_to (or
    # today's UAE date if no period_info.date_to), oldest first.
    if format == "pdf" and not lite:
        try:
            _trend_branches = period_info.get("branches_selected") or None
            if _trend_branches and isinstance(_trend_branches, list) and len(_trend_branches) == 0:
                _trend_branches = None
            _trend_map = await _gmd_making_pct_4w_trend(
                end_date=(period_info.get("date_to") or ""),
                allowed_branches=_trend_branches,
            )
            # Attach to the existing kpi["gold_making_discount"]["by_branch"]
            # rows so the PDF can pick them up without a separate kwarg.
            _gmd_block = (kpi or {}).get("gold_making_discount") or {}
            for _br_row in (_gmd_block.get("by_branch") or []):
                _bname = (_br_row.get("branch") or "").upper().strip()
                _br_row["making_pct_4w"] = _trend_map.get(_bname, [])
            logger.info(
                f"[v213.83] Making % 4-week trend computed for {len(_trend_map)} branches."
            )
        except Exception as _trd:
            logger.warning(f"export-report: making-pct 4w trend failed (non-fatal): {_trd}")

    # pt.295 / pt.296 — Export parity with the WhatsApp Daily Sales report (PDF AND Excel):
    # (a) Studded Discount comes from kpi["studded_discount"] (fresh dashboard payload);
    #     when an older frontend payload lacks it, rebuild it from the same dashboard call.
    # (b) store-wise Walk-ins vs Bills block, scoped to the caller's branches + selection.
    walkin_summary = None
    if not lite:
        _sel_wi = period_info.get("branches_selected") if isinstance(period_info, dict) else None
        if not (isinstance(_sel_wi, list) and _sel_wi):
            _sel_wi = None
        if isinstance(kpi, dict) and not isinstance(kpi.get("studded_discount"), dict) and period_info.get("date_from") and period_info.get("date_to"):
            try:
                _fresh = await get_dashboard_v2(
                    employee_id=employee_id, period="custom", year=None, month=None,
                    from_date=period_info.get("date_from"), to_date=period_info.get("date_to"),
                    branch=(",".join(_sel_wi) if _sel_wi else None), article_type=None)
                if isinstance(_fresh, dict) and isinstance((_fresh.get("kpi") or {}).get("studded_discount"), dict):
                    kpi["studded_discount"] = _fresh["kpi"]["studded_discount"]
            except Exception as _sde:
                logger.warning(f"export-report: studded discount rebuild failed (non-fatal): {_sde}")
        try:
            from routes.walk_ins import build_walkin_summary_for_pdf
            from helpers.branch_scope import get_user_allowed_branches
            from database import db as _db
            _allowed = await get_user_allowed_branches(_db, employee_id)
            _wi_branches = _sel_wi
            if _allowed is not None:
                _allowed_up = {a.upper() for a in _allowed}
                _wi_branches = [b for b in (_sel_wi or list(_allowed)) if b.upper() in _allowed_up] or list(_allowed)
            walkin_summary = await build_walkin_summary_for_pdf(
                period_info.get("date_from") or "", period_info.get("date_to") or "", _wi_branches)
        except Exception as _wie:
            logger.warning(f"export-report: walk-in block failed (non-fatal): {_wie}")

    # pt.304 — Karat Trend (Gold GP % per karat, last 6 months) for PDF + Excel; same scope as the report.
    karat_trend = None
    if not lite:
        try:
            from .dashboard import build_karat_trend
            _sel_kt = period_info.get("branches_selected") if isinstance(period_info, dict) else None
            _art_kt = period_info.get("articles_selected") if isinstance(period_info, dict) else None
            karat_trend = await build_karat_trend(
                employee_id, to_date=period_info.get("date_to") or period_info.get("date_from"),
                branch=(",".join(_sel_kt) if isinstance(_sel_kt, list) and _sel_kt else None),
                article_type=(",".join(_art_kt) if isinstance(_art_kt, list) and _art_kt else None))
            if karat_trend.get("access") == "none":
                karat_trend = None
        except Exception as _kte:
            logger.warning(f"export-report: karat trend failed (non-fatal): {_kte}")
            karat_trend = None

    if format == "excel":
        # CPU-bound (openpyxl) — offload to thread pool so the asyncio
        # event loop keeps serving other requests while the workbook is
        # being built. Without this, a 10-second generation blocks every
        # other HTTP call on the single Render worker.
        return await asyncio.to_thread(
            _generate_excel,
            kpi, period_info, branches, salespeople,
            branch_gold_purity, branch_studded_articles,
            name_to_code, targets_data, target_history,
            walkin_summary,  # pt.296: Walk-ins vs Bills (export parity)
            karat_trend,  # pt.304: Gold GP % trend by karat
        )
    else:
        # pt.31 — Promotion Expense (zero-making) incl. GROSS WEIGHT so the
        # on-demand PDF matches the mobile card / daily report. None on 403/empty.
        promo_summary = None
        try:
            from routes.incentive_exemptions import build_promo_summary_for_pdf
            _sel_b = period_info.get("branches_selected") if isinstance(period_info, dict) else None
            promo_summary = await build_promo_summary_for_pdf(
                employee_id,
                date_from=period_info.get("date_from"),
                date_to=period_info.get("date_to"),
                branch=(",".join(_sel_b) if isinstance(_sel_b, list) and _sel_b else None),
            )
        except Exception as _pe:
            logger.warning(f"export-report: promo-expense summary failed (non-fatal): {_pe}")
        try:
            return await asyncio.to_thread(
                _generate_pdf,
                kpi, period_info, branches, salespeople,
                branch_gold_purity, branch_studded_articles,
                name_to_code, monthly_trend, targets_data, target_history,
                lite,  # v213.3: pipe lite flag through so heavy sections can be skipped
                monthly_trend_group,  # v213.39: optional whole-company trend for dual-line cover chart
                salesperson_periodicity,  # v213.74: per-salesperson DTD/MTD/YTD
                category_periodicity,    # v213.75: per-category DTD/MTD/YTD
                slow_pace_bottom5,        # v213.79: bottom-5 slow-pace salespeople
                promo_expense=promo_summary,  # pt.31: zero-making promo expense + gross wt
                walkin_summary=walkin_summary,  # pt.295: store-wise Walk-ins vs Bills (export parity)
                karat_trend=karat_trend,  # pt.304: Gold GP % trend by karat
                staff_targets=staff_targets,  # pt.389: staff targets & schemes by store
            )
        except Exception as _pe:
            # PDF generation errors are otherwise opaque to the frontend
            # ("Download failed. Please try again.") — log the full
            # traceback so production crashes are debuggable.
            import traceback as _tb
            logger.error(f"export-report PDF generation crashed: {_pe}\n{_tb.format_exc()}")
            raise HTTPException(status_code=500, detail=f"PDF generation failed: {type(_pe).__name__}: {str(_pe)[:200]}")


# v213.34 (19/05/2026): _fmt and _generate_pdf moved into reports/pdf_generator.py
# to keep this routes module focused on HTTP wiring. The names are re-exported
# here so the long-standing imports from `routes.sales_dashboard` keep working
# (notably `routes.scheduled_reports` which imports `_generate_pdf`).


def _metal_wt_text(total_wt, silver_wt, unit: str = " gm") -> str:
    """pt.466 — Excel twin of pdf_generator._metal_wt_cell: silver grams are not clubbed into the gold/studded weight."""
    total, silver = float(total_wt or 0), float(silver_wt or 0)
    metal = max(total - silver, 0.0)
    if silver <= 0:
        return f"{total:,.1f}{unit}"
    if metal <= 0.05:
        return f"{silver:,.1f}{unit} (Ag)"
    return f"{metal:,.1f}{unit} + {silver:,.1f}{unit} Ag"


def _gold_gp_pct_xl(v: dict) -> str:
    """pt.296 — Gold GP % = (Making GP + Stone GP) / Net Sales (Excel cell text)."""
    p = v.get("gp_pct") if isinstance(v, dict) else None
    if p is None:
        net = (v or {}).get("net_amount") or 0
        tp = (v or {}).get("total_profit")
        if tp is None:
            tp = ((v or {}).get("making_profit") or 0) + ((v or {}).get("stone_profit") or 0)
        p = (tp / net * 100) if net > 0 else 0
    return f"{p:.1f}%"


def _gold_gp_tier_legend_xl() -> str:
    from helpers.gold_gp_tiers import get_gold_gp_tiers
    tiers = get_gold_gp_tiers()
    order = sorted(tiers, key=lambda k: -int(k[:-1]) if k[:-1].isdigit() else 0)
    return "Gold GP % colour - green / amber floors (red below amber): " + " | ".join(
        f"{k} >= {tiers[k]['green']:g}% / >= {tiers[k]['amber']:g}%" for k in order)


def _style_gold_gp_cell(cell, v: dict, purity: str) -> None:
    """pt.297 — colour a Gold GP % cell green / amber / red per karat tier."""
    from openpyxl.styles import Font, PatternFill
    from helpers.gold_gp_tiers import tier_for, tier_colors
    p = (v or {}).get("gp_pct")
    if p is None:
        net = (v or {}).get("net_amount") or 0
        tp = (v or {}).get("total_profit")
        if tp is None:
            tp = ((v or {}).get("making_profit") or 0) + ((v or {}).get("stone_profit") or 0)
        p = (tp / net * 100) if net > 0 else None
    tc = tier_colors((v or {}).get("gp_tier") or tier_for(purity, p))
    if tc:
        cell.font = Font(bold=True, color=tc["hex"], size=10)
        cell.fill = PatternFill(start_color=tc["fill"], end_color=tc["fill"], fill_type="solid")
    else:
        cell.font = Font(bold=True, color="B7791F", size=10)


def _generate_excel(kpi: dict, period_info: dict, branches: list = None, salespeople: list = None, branch_gold_purity: dict = None, branch_studded_articles: dict = None, name_to_code: dict = None, targets_data: dict = None, target_history: list = None, walkin_summary: dict = None, karat_trend: dict = None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"

    # Styles
    header_font = Font(bold=True, color="FFFFFF", size=10)
    header_fill = PatternFill(start_color="8B1A3A", end_color="8B1A3A", fill_type="solid")
    gold_fill = PatternFill(start_color="D4A017", end_color="D4A017", fill_type="solid")
    blue_fill = PatternFill(start_color="1565C0", end_color="1565C0", fill_type="solid")
    studded_fill = PatternFill(start_color="90CAF9", end_color="90CAF9", fill_type="solid")
    alt_fill = PatternFill(start_color="F8F9FB", end_color="F8F9FB", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="E5E7EB"),
        right=Side(style="thin", color="E5E7EB"),
        top=Side(style="thin", color="E5E7EB"),
        bottom=Side(style="thin", color="E5E7EB"),
    )
    right_align = Alignment(horizontal="right")

    row = 1
    # Title
    ws.cell(row=row, column=1, value="Nishka Jewellery - Sales Report").font = Font(bold=True, size=14, color="8B1A3A")
    row += 1
    period_text = period_info.get("label", "")
    if period_info.get("date_from") and period_info.get("date_to"):
        def _to_ddmmyyyy_xl(d):
            try:
                parts = d.split("-")
                return f"{parts[2]}/{parts[1]}/{parts[0]}"
            except Exception:
                return d
        period_text += f" ({_to_ddmmyyyy_xl(period_info['date_from'])} to {_to_ddmmyyyy_xl(period_info['date_to'])})"
    ws.cell(row=row, column=1, value=period_text).font = Font(size=10, color="64748B")
    row += 2

    # ── pt.297 — Sheet tabs: Summary · Discounts · Walk-ins · Branches ──────
    # Each tab carries the same title/period header; `_use_sheet` switches the
    # active sheet + row cursor so the table-building code below is unchanged.
    _sheet_rows = {"Summary": row}
    for _nm in ("Discounts", "Walk-ins", "Branches"):
        _w = wb.create_sheet(_nm)
        _w.cell(row=1, column=1, value=f"Nishka Jewellery - Sales Report - {_nm}").font = Font(bold=True, size=14, color="8B1A3A")
        _w.cell(row=2, column=1, value=period_text).font = Font(size=10, color="64748B")
        _sheet_rows[_nm] = 4

    def _use_sheet(name: str):
        nonlocal ws, row
        _sheet_rows[ws.title] = row
        ws = wb[name]
        row = _sheet_rows[name]

    # KPI Summary
    ws.cell(row=row, column=1, value="KPI Summary").font = Font(bold=True, size=12)
    row += 1
    kpi_headers = ["Metric", "Value"]
    for c, h in enumerate(kpi_headers, 1):
        cell = ws.cell(row=row, column=c, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = thin_border
    row += 1

    kpi_rows = [
        ("Turnover (Net)", f"AED {_fmt(kpi.get('turnover_net', 0))}"),
        ("Avg Turnover/Day", f"AED {_fmt(kpi.get('avg_turnover', 0))}"),
        ("Gold Gross Weight", f"{kpi.get('total_gold_weight', 0):,.3f} gm"),
        ("Avg Gold Weight/Day", f"{kpi.get('avg_weight', 0):,.3f} gm"),
        ("Studded Value", f"AED {_fmt(kpi.get('diamond_silver_value', 0))}"),
        ("Avg Studded/Day", f"AED {_fmt(kpi.get('avg_studded', 0))}"),
        ("Gross Profit", f"AED {_fmt(kpi.get('gross_profit', 0))}"),
        ("Profit Margin", f"{((kpi.get('gross_profit',0) / max(kpi.get('turnover_net',1),1)) * 100):.1f}%"),
        ("Total Bills (net of returns)", f"{kpi.get('total_bills', 0):,}"),
        ("Returns (excluded)", f"{kpi.get('total_returns', 0):,}"),
        ("Avg Bills/Day", f"{kpi.get('avg_bills', 0):.1f}"),
        ("Data Days", f"{kpi.get('num_data_days', 0)}"),
    ]
    for i, (metric, val) in enumerate(kpi_rows):
        c1 = ws.cell(row=row, column=1, value=metric)
        c2 = ws.cell(row=row, column=2, value=val)
        c1.border = thin_border
        c2.border = thin_border
        c2.alignment = right_align
        if i % 2 == 1:
            c1.fill = alt_fill
            c2.fill = alt_fill
        row += 1
    row += 1

    # ============ TARGETS — MTD & YTD ============
    # User explicitly asked for the target/achievement section to be in
    # both PDF and Excel. Renders MTD + YTD rows for Sales & GP with
    # tier-coloured % cells, then optional per-branch table.
    try:
        t_totals = (targets_data or {}).get("totals") or {}
        t_mtd = t_totals.get("mtd") or {}
        t_ytd = t_totals.get("ytd") or {}
        if t_mtd or t_ytd:
            tier_fills = {
                "green": PatternFill(start_color="D1FAE5", end_color="D1FAE5", fill_type="solid"),
                "amber": PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
                "red": PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
            }
            tier_fonts = {
                "green": Font(bold=True, color="065F46", size=10),
                "amber": Font(bold=True, color="92400E", size=10),
                "red": Font(bold=True, color="991B1B", size=10),
            }
            ws.cell(row=row, column=1, value="Targets - Sales & GP Achievement").font = Font(bold=True, size=12)
            row += 1
            t_headers = ["Period", "Sales Actual", "Sales Target", "Sales %", "GP Actual", "GP Target", "GP %"]
            for c, h in enumerate(t_headers, 1):
                cell = ws.cell(row=row, column=c, value=h)
                cell.font = header_font
                cell.fill = header_fill
                cell.border = thin_border
                cell.alignment = Alignment(horizontal="center")
            row += 1
            for label, m in (("DTD", t_totals.get("dtd") or {}), ("MTD", t_mtd), ("YTD", t_ytd)):
                if not m:
                    continue
                s = m.get("sales") or {}
                g = m.get("gp") or {}
                ws.cell(row=row, column=1, value=label).font = Font(bold=True, size=10)
                ws.cell(row=row, column=2, value=f"AED {_fmt(s.get('actual') or 0)}").alignment = right_align
                ws.cell(row=row, column=3, value=f"AED {_fmt(s.get('target') or 0)}").alignment = right_align
                s_pct_cell = ws.cell(row=row, column=4, value=f"{(s.get('achievement_pct') or 0):.1f}%")
                s_pct_cell.alignment = right_align
                s_tier = s.get("tier") or "red"
                s_pct_cell.fill = tier_fills.get(s_tier, tier_fills["red"])
                s_pct_cell.font = tier_fonts.get(s_tier, tier_fonts["red"])
                ws.cell(row=row, column=5, value=f"AED {_fmt(g.get('actual') or 0)}").alignment = right_align
                ws.cell(row=row, column=6, value=f"AED {_fmt(g.get('target') or 0)}").alignment = right_align
                g_pct_cell = ws.cell(row=row, column=7, value=f"{(g.get('achievement_pct') or 0):.1f}%")
                g_pct_cell.alignment = right_align
                g_tier = g.get("tier") or "red"
                g_pct_cell.fill = tier_fills.get(g_tier, tier_fills["red"])
                g_pct_cell.font = tier_fonts.get(g_tier, tier_fonts["red"])
                for c in range(1, 8):
                    ws.cell(row=row, column=c).border = thin_border
                row += 1
            row += 1

            # Per-branch target rows
            br_targets = (targets_data or {}).get("branches") or []
            if len(br_targets) > 1:
                ws.cell(row=row, column=1, value="Targets by Branch").font = Font(bold=True, size=11)
                row += 1
                b_headers = ["Branch", "MTD Sales %", "MTD GP %", "YTD Sales %", "YTD GP %"]
                for c, h in enumerate(b_headers, 1):
                    cell = ws.cell(row=row, column=c, value=h)
                    cell.font = header_font
                    cell.fill = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
                    cell.border = thin_border
                    cell.alignment = Alignment(horizontal="center")
                row += 1
                for br in br_targets:
                    bm = br.get("mtd") or {}
                    by = br.get("ytd") or {}
                    cells_meta = [
                        (2, (bm.get("sales") or {})),
                        (3, (bm.get("gp") or {})),
                        (4, (by.get("sales") or {})),
                        (5, (by.get("gp") or {})),
                    ]
                    ws.cell(row=row, column=1, value=(br.get("branch") or "").title()).font = Font(bold=True, size=10)
                    for col, metric in cells_meta:
                        cell = ws.cell(row=row, column=col, value=f"{(metric.get('achievement_pct') or 0):.1f}%")
                        cell.alignment = right_align
                        tier = metric.get("tier") or "red"
                        cell.fill = tier_fills.get(tier, tier_fills["red"])
                        cell.font = tier_fonts.get(tier, tier_fonts["red"])
                    for c in range(1, 6):
                        ws.cell(row=row, column=c).border = thin_border
                    row += 1
                row += 1

            # N-Month Achievement Trend table — companion to the PDF
            # sparkline. Plain text columns since Excel sparklines require
            # an OOXML extension that openpyxl doesn't render reliably.
            hist = target_history or []
            if len(hist) >= 2:
                hist_ordered = list(reversed(hist))
                n_months = len(hist_ordered)
                month_lbls = [
                    f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][h['month']-1]} {h['year']}"
                    for h in hist_ordered
                ]
                ws.cell(row=row, column=1, value=f"{n_months}-Month Achievement Trend").font = Font(bold=True, size=11)
                row += 1
                trend_headers = ["Metric"] + month_lbls + ["Δ (last vs first)"]
                for c, h in enumerate(trend_headers, 1):
                    cell = ws.cell(row=row, column=c, value=h)
                    cell.font = header_font
                    cell.fill = PatternFill(start_color="374151", end_color="374151", fill_type="solid")
                    cell.border = thin_border
                    cell.alignment = Alignment(horizontal="center")
                row += 1
                combos = [
                    ("MTD Sales %", "mtd", "sales"),
                    ("MTD GP %", "mtd", "gp"),
                    ("YTD Sales %", "ytd", "sales"),
                    ("YTD GP %", "ytd", "gp"),
                ]
                for label, pk, mk in combos:
                    vals = []
                    for h in hist_ordered:
                        m = ((h.get("data") or {}).get("totals") or {}).get(pk) or {}
                        v = (m.get(mk) or {})
                        vals.append(float(v.get("achievement_pct") or 0))
                    if not any(v > 0 for v in vals):
                        continue
                    ws.cell(row=row, column=1, value=label).font = Font(bold=True, size=10)
                    for i, v in enumerate(vals):
                        ws.cell(row=row, column=2 + i, value=f"{v:.1f}%").alignment = right_align
                    delta = vals[-1] - vals[0]
                    delta_col = 2 + len(vals)
                    cell = ws.cell(row=row, column=delta_col, value=f"{'+' if delta > 0 else ''}{delta:.1f}pp")
                    cell.alignment = right_align
                    if delta > 0.5:
                        cell.fill = tier_fills["green"]
                        cell.font = tier_fonts["green"]
                    elif delta < -0.5:
                        cell.fill = tier_fills["red"]
                        cell.font = tier_fonts["red"]
                    for c in range(1, delta_col + 1):
                        ws.cell(row=row, column=c).border = thin_border
                    row += 1
                row += 1
    except Exception as _xte:
        logger.warning(f"export-report: excel target section failed: {_xte}")

    # Gold Purity Sales Breakdown
    gpb_sales = kpi.get("gold_purity_breakdown", {})
    if gpb_sales:
        ws.cell(row=row, column=1, value="Gold Jewellery - Purity Breakdown").font = Font(bold=True, size=12)
        row += 1
        gs_headers = ["Purity", "Net Amount", "Weight (gm)", "Bills", "% of Gold"]
        for c, h in enumerate(gs_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF", size=10)
            cell.fill = gold_fill
            cell.border = thin_border
        row += 1
        total_gold_sales = sum(v.get("net_amount", 0) for k, v in gpb_sales.items() if k != "OTHER")
        total_gold_wt = sum(v.get("gross_wt", 0) for k, v in gpb_sales.items() if k != "OTHER")
        for i, (purity, v) in enumerate(sorted(gpb_sales.items(), key=lambda x: -(x[1].get("net_amount", 0)))):
            if purity == "OTHER":
                continue
            pct = (v.get("net_amount", 0) / total_gold_sales * 100) if total_gold_sales > 0 else 0
            ws.cell(row=row, column=1, value=purity).border = thin_border
            c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('net_amount', 0))}")
            c2.border = thin_border; c2.alignment = right_align
            c3 = ws.cell(row=row, column=3, value=f"{v.get('gross_wt', 0):,.3f}")
            c3.border = thin_border; c3.alignment = right_align
            c4 = ws.cell(row=row, column=4, value=str(v.get("bills", 0)))
            c4.border = thin_border; c4.alignment = right_align
            c5 = ws.cell(row=row, column=5, value=f"{pct:.1f}%")
            c5.border = thin_border; c5.alignment = right_align
            if i % 2 == 1:
                for cc in range(1, 6):
                    ws.cell(row=row, column=cc).fill = alt_fill
            row += 1
        # Total row
        for c, val in enumerate(["Total", f"AED {_fmt(total_gold_sales)}", f"{total_gold_wt:,.3f}", "", "100%"], 1):
            cell = ws.cell(row=row, column=c, value=val)
            cell.border = thin_border
            cell.font = Font(bold=True)
            if c > 1:
                cell.alignment = right_align
        row += 2

    # Studded Jewellery - Category Sales Breakdown
    ab = kpi.get("article_breakdown", [])
    studded_articles = [a for a in ab if not a.get("is_gold", False)] if ab else []
    if not studded_articles:
        sb = kpi.get("studded_breakdown", {})
        if sb:
            studded_articles = [{"label": k, "sales_amount": v, "gross_wt": 0, "bills": 0, "is_gold": False} for k, v in sb.items()]
    if studded_articles:
        ws.cell(row=row, column=1, value="Studded Jewellery - Category Breakdown").font = Font(bold=True, size=12)
        row += 1
        ss_headers = ["Category", "Net Amount", "Weight (gm)", "Bills", "% of Studded"]
        studded_fill_hdr = PatternFill(start_color="7C3AED", end_color="7C3AED", fill_type="solid")
        for c, h in enumerate(ss_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF", size=10)
            cell.fill = studded_fill_hdr
            cell.border = thin_border
        row += 1
        total_studded_sales = sum(a.get("sales_amount", 0) for a in studded_articles)
        for i, a in enumerate(sorted(studded_articles, key=lambda x: -(x.get("sales_amount", 0)))):
            pct = (a.get("sales_amount", 0) / total_studded_sales * 100) if total_studded_sales > 0 else 0
            ws.cell(row=row, column=1, value=a.get("label", a.get("article_type", ""))).border = thin_border
            c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(a.get('sales_amount', 0))}")
            c2.border = thin_border; c2.alignment = right_align
            c3 = ws.cell(row=row, column=3, value=f"{a.get('gross_wt', 0):,.3f}")
            c3.border = thin_border; c3.alignment = right_align
            c4 = ws.cell(row=row, column=4, value=str(a.get("bills", 0)))
            c4.border = thin_border; c4.alignment = right_align
            c5 = ws.cell(row=row, column=5, value=f"{pct:.1f}%")
            c5.border = thin_border; c5.alignment = right_align
            if i % 2 == 1:
                for cc in range(1, 6):
                    ws.cell(row=row, column=cc).fill = alt_fill
            row += 1
        # Total row
        for c, val in enumerate(["Total", f"AED {_fmt(total_studded_sales)}", "", "", "100%"], 1):
            cell = ws.cell(row=row, column=c, value=val)
            cell.border = thin_border
            cell.font = Font(bold=True)
            if c > 1:
                cell.alignment = right_align
        row += 2

    # Profit Breakdown
    ws.cell(row=row, column=1, value="Profit Breakdown").font = Font(bold=True, size=12)
    row += 1
    for c, h in enumerate(["Category", "Amount", "% of Total"], 1):
        cell = ws.cell(row=row, column=c, value=h)
        cell.font = header_font
        cell.fill = blue_fill
        cell.border = thin_border
    row += 1

    gp = kpi.get("gross_profit", 0) or 1
    profit_rows = [
        ("Gold Gross Profit", f"AED {_fmt(kpi.get('gold_gross_profit', kpi.get('gold_making_profit', 0)))}", f"{(kpi.get('gold_gross_profit', kpi.get('gold_making_profit', 0)) / gp * 100):.1f}%"),
        ("  Making Profit", f"AED {_fmt(kpi.get('gold_making_profit', 0))}", ""),
        ("  Stone Profit", f"AED {_fmt(kpi.get('gold_stone_profit', 0))}", ""),
        ("Studded Profit", f"AED {_fmt(kpi.get('diamond_profit', 0))}", f"{(kpi.get('diamond_profit', 0) / gp * 100):.1f}%"),
    ]
    spb = kpi.get("studded_profit_breakdown", {})
    for name, val in sorted(spb.items(), key=lambda x: -(x[1].get("profit", 0) if isinstance(x[1], dict) else x[1])):
        profit_val = val.get("profit", 0) if isinstance(val, dict) else val
        profit_rows.append((f"  {name}", f"AED {_fmt(profit_val)}", ""))

    for i, (cat, amt, pct) in enumerate(profit_rows):
        ws.cell(row=row, column=1, value=cat).border = thin_border
        c2 = ws.cell(row=row, column=2, value=amt)
        c2.border = thin_border
        c2.alignment = right_align
        c3 = ws.cell(row=row, column=3, value=pct)
        c3.border = thin_border
        c3.alignment = right_align
        row += 1
    row += 1

    # Gold Purity Table
    gpb = kpi.get("gold_purity_breakdown", {})
    if gpb:
        ws.cell(row=row, column=1, value="Gold Profit by Karat").font = Font(bold=True, size=12)
        row += 1
        gold_headers = ["Purity", "Making GP", "Stone GP", "Total GP", "Making %", "Gold GP %", "Discount", "Discount %"]
        for c, h in enumerate(gold_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="1A1A2E", size=10)
            cell.fill = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
            cell.border = thin_border
        row += 1
        for i, (purity, v) in enumerate(sorted(gpb.items(), key=lambda x: -(x[1].get("net_amount", 0)))):
            if purity == "OTHER":
                continue
            _tp = v.get('total_profit')
            if _tp is None:
                _tp = (v.get('making_profit', 0) or 0) + (v.get('stone_profit', 0) or 0)
            ws.cell(row=row, column=1, value=purity).border = thin_border
            c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('making_profit', 0))}")
            c2.border = thin_border
            c2.alignment = right_align
            c3 = ws.cell(row=row, column=3, value=f"AED {_fmt(v.get('stone_profit', 0))}")
            c3.border = thin_border
            c3.alignment = right_align
            c4 = ws.cell(row=row, column=4, value=f"AED {_fmt(_tp)}")
            c4.border = thin_border
            c4.alignment = right_align
            c5 = ws.cell(row=row, column=5, value=f"{v.get('making_profit_pct', 0):.1f}%")
            c5.border = thin_border
            c5.alignment = right_align
            c5b = ws.cell(row=row, column=6, value=_gold_gp_pct_xl(v))
            c5b.border = thin_border
            c5b.alignment = right_align
            c6 = ws.cell(row=row, column=7, value=f"AED {_fmt(v.get('discount', 0))}")
            c6.border = thin_border
            c6.alignment = right_align
            c7 = ws.cell(row=row, column=8, value=f"{v.get('discount_pct', 0):.1f}%")
            c7.border = thin_border
            c7.alignment = right_align
            if i % 2 == 1:
                for col in range(1, 9):
                    ws.cell(row=row, column=col).fill = alt_fill
            _style_gold_gp_cell(c5b, v, purity)  # after alt-fill so the tier colour wins
            row += 1
        ws.cell(row=row, column=1, value=_gold_gp_tier_legend_xl()).font = Font(size=8, italic=True, color="6B7280")
        row += 2

    # pt.304 — Karat Trend (Gold GP % + Net sales per karat, last N months)
    if isinstance(karat_trend, dict) and karat_trend.get("karats") and karat_trend.get("months"):
        from helpers.gold_gp_tiers import tier_colors as _tier_colors
        _kt_months = karat_trend["months"]
        ws.cell(row=row, column=1, value=f"Gold GP % Trend by Karat - last {len(_kt_months)} months").font = Font(bold=True, size=12)
        row += 1
        kt_headers = ["Karat", "Metric"] + [m["label"] + (" (MTD)" if m.get("partial") else "") for m in _kt_months] + ["vs prev month"]
        for c, h in enumerate(kt_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF", size=10)
            cell.fill = PatternFill(start_color="B7791F", end_color="B7791F", fill_type="solid")
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center")
        row += 1
        for i, k in enumerate(karat_trend["karats"]):
            # row 1 — Gold GP % (tier coloured)
            ws.cell(row=row, column=1, value=k["purity"]).font = Font(bold=True, size=10)
            ws.cell(row=row, column=2, value="Gold GP %").font = Font(size=9, color="6B7280")
            for j, p in enumerate(k["points"]):
                c = ws.cell(row=row, column=3 + j, value=(f"{p['gp_pct']:.1f}%" if p.get("gp_pct") is not None else "-"))
                c.border = thin_border
                c.alignment = right_align
                tc = _tier_colors(p.get("tier")) if p.get("gp_pct") is not None else None
                if tc:
                    c.font = Font(bold=True, color=tc["hex"], size=10)
                    c.fill = PatternFill(start_color=tc["fill"], end_color=tc["fill"], fill_type="solid")
            d = k.get("delta_pct")
            dc = ws.cell(row=row, column=3 + len(_kt_months),
                         value=("-" if d is None else f"{'▲' if d > 0.005 else '▼' if d < -0.005 else '▬'} {abs(d):.1f} pt"))
            dc.border = thin_border
            dc.alignment = right_align
            dc.font = Font(bold=True, size=10, color=("15803D" if (d or 0) > 0.005 else "B91C1C" if (d or 0) < -0.005 else "6B7280"))
            for col in (1, 2):
                ws.cell(row=row, column=col).border = thin_border
            row += 1
            # row 2 — Net sales
            ws.cell(row=row, column=1, value="").border = thin_border
            ws.cell(row=row, column=2, value="Net sales (AED)").font = Font(size=9, color="6B7280")
            ws.cell(row=row, column=2).border = thin_border
            for j, p in enumerate(k["points"]):
                c = ws.cell(row=row, column=3 + j, value=(f"AED {_fmt(p['net'])}" if p.get("net", 0) > 0 else "-"))
                c.border = thin_border
                c.alignment = right_align
                c.font = Font(size=9)
            ws.cell(row=row, column=3 + len(_kt_months), value="").border = thin_border
            if i % 2 == 1:
                for col in range(1, 4 + len(_kt_months)):
                    if ws.cell(row=row - 1, column=col).fill.fill_type != "solid":
                        ws.cell(row=row - 1, column=col).fill = alt_fill
                    ws.cell(row=row, column=col).fill = alt_fill
            row += 1
        ws.cell(row=row, column=1, value="Gold GP % = (Making GP + Stone GP) / Net sales per calendar month; colours follow the per-karat tiers above; up/down = change in percentage points vs the previous month.").font = Font(size=8, italic=True, color="6B7280")
        row += 2

    # Studded Article Breakdown (with Diamond Discount)
    spb_data = kpi.get("studded_profit_breakdown", {})
    if spb_data and any(isinstance(v, dict) for v in spb_data.values()):
        ws.cell(row=row, column=1, value="Studded Article Breakdown").font = Font(bold=True, size=12)
        row += 1
        art_fill = PatternFill(start_color="7C3AED", end_color="7C3AED", fill_type="solid")
        art_alt = PatternFill(start_color="F5F3FF", end_color="F5F3FF", fill_type="solid")
        for c, h in enumerate(["Article", "Profit", "Discount", "Disc %", "Net Disc %"], 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF", size=10)
            cell.fill = art_fill
            cell.border = thin_border
        row += 1
        for i, (article, v) in enumerate(sorted(spb_data.items(), key=lambda x: -(x[1].get("profit", 0) if isinstance(x[1], dict) else x[1]))):
            if isinstance(v, dict):
                ws.cell(row=row, column=1, value=article).border = thin_border
                c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('profit', 0))}")
                c2.border = thin_border
                c2.alignment = right_align
                c3 = ws.cell(row=row, column=3, value=f"AED {_fmt(v.get('discount', 0))}")
                c3.border = thin_border
                c3.alignment = right_align
                label = v.get("special_discount_label", "-")
                special = v.get("special_discount_pct", 0)
                disc_col = f"{label} {special:.1f}%" if label != "-" else "-"
                c4 = ws.cell(row=row, column=4, value=disc_col)
                c4.border = thin_border
                c4.alignment = right_align
                c5 = ws.cell(row=row, column=5, value=f"{v.get('net_discount_pct', 0):.1f}%")
                c5.border = thin_border
                c5.alignment = right_align
                if i % 2 == 1:
                    for col in range(1, 6):
                        ws.cell(row=row, column=col).fill = art_alt
                row += 1
        row += 1

    # Studded Purity Table
    spurity = kpi.get("studded_purity_breakdown", {})
    if spurity:
        ws.cell(row=row, column=1, value="Studded Profit by Karat").font = Font(bold=True, size=12)
        row += 1
        stud_headers = ["Purity", "Profit", "Discount", "Discount %"]
        for c, h in enumerate(stud_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="1A1A2E", size=10)
            cell.fill = PatternFill(start_color="BBDEFB", end_color="BBDEFB", fill_type="solid")
            cell.border = thin_border
        row += 1
        for i, (purity, v) in enumerate(sorted(spurity.items(), key=lambda x: -(x[1].get("profit", 0)))):
            if purity == "OTHER":
                continue
            ws.cell(row=row, column=1, value=purity).border = thin_border
            c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('profit', 0))}")
            c2.border = thin_border
            c2.alignment = right_align
            c3 = ws.cell(row=row, column=3, value=f"AED {_fmt(v.get('discount', 0))}")
            c3.border = thin_border
            c3.alignment = right_align
            c4 = ws.cell(row=row, column=4, value=f"{v.get('discount_pct', 0):.1f}%")
            c4.border = thin_border
            c4.alignment = right_align
            if i % 2 == 1:
                for col in range(1, 5):
                    ws.cell(row=row, column=col).fill = alt_fill
            row += 1
        row += 1

    # ── Branches tab ────────────────────────────────────────────────────────
    _use_sheet("Branches")
    if not branches:
        ws.cell(row=row, column=1, value="No branch data for this period.").font = Font(size=10, italic=True, color="6B7280")
        row += 2

    # Branch Breakdown
    if branches:
        ws.cell(row=row, column=1, value="Branch-wise Performance").font = Font(bold=True, size=12)
        row += 1
        branch_headers = ["Branch", "Sales", "Profit", "Margin %", "Gold Wt", "Studded", "Bills", "Staff", "Avg/Day"]
        branch_fill = PatternFill(start_color="374151", end_color="374151", fill_type="solid")
        num_days = kpi.get("num_data_days", 1) or 1
        for c, h in enumerate(branch_headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF", size=9)
            cell.fill = branch_fill
            cell.border = thin_border
        row += 1
        for i, b in enumerate(branches):
            b_sales = b.get("sales_amount", 0)
            b_profit = b.get("profit", 0)
            margin = f"{(b_profit / b_sales * 100):.1f}%" if b_sales > 0 else "0%"
            vals = [
                b.get("branch", ""),
                f"AED {_fmt(b_sales)}",
                f"AED {_fmt(b_profit)}",
                margin,
                _metal_wt_text(b.get("gross_wt", 0), b.get("silver_wt", 0)),
                f"AED {_fmt(b.get('studded_value', 0))}",
                str(b.get("bills", 0)),
                str(b.get("salespeople_count", 0)),
                f"AED {_fmt(b_sales / num_days)}",
            ]
            for c, v in enumerate(vals, 1):
                cell = ws.cell(row=row, column=c, value=v)
                cell.border = thin_border
                if c > 1:
                    cell.alignment = right_align
                if i % 2 == 1:
                    cell.fill = alt_fill
            row += 1
        row += 1

        # All Employees per branch (ranked by profit)
        if salespeople:
            ws.cell(row=row, column=1, value="Employee Rankings by Profit").font = Font(bold=True, size=12)
            row += 1
            perf_fill = PatternFill(start_color="6B7280", end_color="6B7280", fill_type="solid")
            perf_alt = PatternFill(start_color="FFF9F0", end_color="FFF9F0", fill_type="solid")
            code_map_xl = name_to_code or {}
            def _lookup_code_xl(sp_name: str) -> str:
                if not sp_name:
                    return "-"
                key = sp_name.strip().upper()
                if key in code_map_xl:
                    return code_map_xl[key]
                first = key.split(" ")[0] if key else ""
                if first and first in code_map_xl:
                    return code_map_xl[first]
                return "-"
            for b in branches:
                branch_name = b.get("branch", "")
                branch_sp = sorted([sp for sp in salespeople if sp.get("branch") == branch_name], key=lambda x: -(x.get("total_profit", 0)))
                if not branch_sp:
                    continue
                for c, h in enumerate([branch_name, "Code", "Profit", "Sales", "Weight", "Bills"], 1):
                    cell = ws.cell(row=row, column=c, value=h)
                    cell.font = Font(bold=True, color="FFFFFF", size=9)
                    cell.fill = perf_fill
                    cell.border = thin_border
                row += 1
                for j, sp in enumerate(branch_sp):
                    sp_name = sp.get('sales_person', '')
                    ws.cell(row=row, column=1, value=f"#{j+1} {sp_name}").border = thin_border
                    c_code = ws.cell(row=row, column=2, value=_lookup_code_xl(sp_name))
                    c_code.border = thin_border; c_code.alignment = right_align
                    c2 = ws.cell(row=row, column=3, value=f"AED {_fmt(sp.get('total_profit', 0))}")
                    c2.border = thin_border; c2.alignment = right_align
                    c3 = ws.cell(row=row, column=4, value=f"AED {_fmt(sp.get('total_sales', 0))}")
                    c3.border = thin_border; c3.alignment = right_align
                    c4 = ws.cell(row=row, column=5, value=_metal_wt_text(sp.get("total_gross_wt", 0), sp.get("silver_wt", 0), unit=""))
                    c4.border = thin_border; c4.alignment = right_align
                    c5 = ws.cell(row=row, column=6, value=str(sp.get("total_bills", 0)))
                    c5.border = thin_border; c5.alignment = right_align
                    if j % 2 == 1:
                        for col in range(1, 7):
                            ws.cell(row=row, column=col).fill = perf_alt
                    row += 1
                row += 1

    # ── pt.296 — Export parity with the PDF / WhatsApp Daily Sales report ──
    # Gold Making Discount → Studded Discount → Walk-ins vs Bills (same maths
    # and the same section order as `_generate_pdf`).
    def _xl_table(title: str, caption: str, headers: list, rows_: list, hdr_hex: str, alt_hex: str, total_row: list = None):
        nonlocal row
        ws.cell(row=row, column=1, value=title).font = Font(bold=True, size=12)
        row += 1
        if caption:
            ws.cell(row=row, column=1, value=caption).font = Font(size=8, italic=True, color="6B7280")
            row += 1
        hdr_fill = PatternFill(start_color=hdr_hex, end_color=hdr_hex, fill_type="solid")
        alt_fill_ = PatternFill(start_color=alt_hex, end_color=alt_hex, fill_type="solid")
        for c, h in enumerate(headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            cell.font = header_font
            cell.fill = hdr_fill
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center")
        row += 1
        for i, vals in enumerate(rows_):
            for c, v in enumerate(vals, 1):
                cell = ws.cell(row=row, column=c, value=v)
                cell.border = thin_border
                if c == 1:
                    cell.font = Font(bold=True, size=10)
                else:
                    cell.alignment = right_align
                if i % 2 == 1:
                    cell.fill = alt_fill_
            row += 1
        if total_row:
            for c, v in enumerate(total_row, 1):
                cell = ws.cell(row=row, column=c, value=v)
                cell.border = thin_border
                cell.font = Font(bold=True, size=10)
                cell.fill = alt_fill_
                if c > 1:
                    cell.alignment = right_align
            row += 1
        row += 1

    def _pct_txt(v):
        return f"{v:.1f}%" if isinstance(v, (int, float)) else "—"

    # ── Discounts tab ───────────────────────────────────────────────────────
    _use_sheet("Discounts")
    _gmd_ok = bool(((kpi.get("gold_making_discount") or {}) if isinstance(kpi, dict) else {}).get("available"))
    _sd_ok = bool(((kpi.get("studded_discount") or {}) if isinstance(kpi, dict) else {}).get("available"))
    if not (_gmd_ok or _sd_ok):
        ws.cell(row=row, column=1, value="No discount data for this period.").font = Font(size=10, italic=True, color="6B7280")
        row += 2

    try:
        gmd = (kpi.get("gold_making_discount") or {}) if isinstance(kpi, dict) else {}
        if gmd.get("available"):
            def _gmd_row(scope, r):
                if not r or not r.get("making_amount"):
                    return None
                return [scope, f"AED {_fmt(r.get('making_amount') or 0)}", f"AED {_fmt(r.get('collected_making') or 0)}",
                        f"AED {_fmt(r.get('discount_aed') or 0)}", _pct_txt(r.get("making_pct")), _pct_txt(r.get("discount_pct"))]
            roll = [x for x in (
                _gmd_row("Combined (GJW + GCGB)", gmd.get("combined") or {}),
                _gmd_row("GJW - Gold Jewellery", (gmd.get("by_article") or {}).get("GJW") or {}),
                _gmd_row("GCGB - Coins & Bars", (gmd.get("by_article") or {}).get("GCGB") or {}),
            ) if x]
            _xl_table("Gold Making Discount",
                      "Discount = Making Amt. - Collected Making | Discount % = Discount / Making Amt. | GP% = Making Profit / Net Sales | <=30% healthy, 30-50% watch, >=50% alert",
                      ["Scope", "Making Amt.", "Collected", "Discount", "GP%", "Discount %"], roll, "1A1A2E", "F9FAFB")
            by_br = gmd.get("by_branch") or []
            if len(by_br) >= 2:
                br_rows = [[(b.get("branch") or "").upper(), _pct_txt(b.get("discount_pct")), _pct_txt((b.get("gjw") or {}).get("discount_pct")),
                            _pct_txt((b.get("gcgb") or {}).get("discount_pct")), _pct_txt(b.get("making_pct")), f"AED {_fmt(b.get('discount_aed') or 0)}"]
                           for b in by_br]
                _xl_table("Gold Making Discount - by Branch", "", ["Branch", "Gold Disc %", "GJW Disc %", "GCGB Disc %", "GP%", "Discount"], br_rows, "1A1A2E", "F9FAFB")
    except Exception as _xg:
        logger.warning(f"export-report: excel gold making discount failed: {_xg}")

    try:
        sd = (kpi.get("studded_discount") or {}) if isinstance(kpi, dict) else {}
        if sd.get("available"):
            def _sd_row(scope, r):
                return [scope, f"AED {_fmt(r.get('net_amount') or 0)}", f"AED {_fmt(r.get('discount_aed') or 0)}", _pct_txt(r.get("discount_pct")),
                        _pct_txt(r.get("diamond_disc_pct")), _pct_txt(r.get("mc_disc_pct")), _pct_txt(r.get("gp_pct"))]
            sd_hdr = ["Scope", "Net Sales", "Discount", "Discount %", "Diamond Disc %", "MC Disc %", "GP%"]
            roll = [_sd_row("Combined (Studded)", sd.get("combined") or {})]
            for art_label, r in sorted((sd.get("by_article") or {}).items(), key=lambda kv: -(kv[1].get("net_amount") or 0)):
                roll.append(_sd_row(art_label, r))
            _xl_table("Studded Discount",
                      "Discount % = Discount / Net Sales | Diamond Disc % = (Diamond charge - collected) / Diamond charge | MC Disc % = Discount / Collected making (Polki & Uncut) | GP% = Profit / Net Sales",
                      sd_hdr, roll, "5B21B6", "F5F3FF")
            by_br = sd.get("by_branch") or []
            if len(by_br) >= 2:
                _xl_table("Studded Discount - by Branch", "", ["Branch"] + sd_hdr[1:],
                          [_sd_row((b.get("branch") or "").upper(), b) for b in by_br], "5B21B6", "F5F3FF")
    except Exception as _xs:
        logger.warning(f"export-report: excel studded discount failed: {_xs}")

    # ── Walk-ins tab ────────────────────────────────────────────────────────
    _use_sheet("Walk-ins")
    try:
        wsum = walkin_summary if (walkin_summary and walkin_summary.get("rows")) else None
        if not wsum:
            ws.cell(row=row, column=1, value="No walk-in data for this period / your stores.").font = Font(size=10, italic=True, color="6B7280")
            row += 2
        if wsum:
            single = bool(wsum.get("single_day"))
            def _conv(r):
                v = r.get("bill_conv_rate")
                return "—" if (r.get("bills_pending") or v is None) else f"{v:.1f}%"
            wi_rows = []
            for r in wsum["rows"]:
                bills = "—" if r.get("bills_pending") else (str(r.get("bills") or 0) + (f" (+{r['untracked']} untracked)" if r.get("untracked") else ""))
                line = [r["branch"], str(r.get("footfall") or 0), str(r.get("groups") or 0), bills, _conv(r),
                        "—" if r.get("no_bill") is None else str(r["no_bill"])]
                if single:
                    line.append(r.get("peak_hour") or "—")
                wi_rows.append(line)
            tot = wsum.get("totals") or {}
            tot_line = ["All stores", str(tot.get("footfall", 0)), str(tot.get("total_groups", 0)), str(tot.get("total_bills", 0)),
                        _conv({"bill_conv_rate": tot.get("bill_conv_rate"), "bills_pending": bool(tot.get("pending_periods"))}),
                        str(max((tot.get("total_groups", 0) or 0) - (tot.get("total_bills", 0) or 0), 0))] + ([""] if single else [])
            _d1, _d2 = wsum.get("date_from") or "", wsum.get("date_to") or ""
            _fd = lambda d: f"{d[8:10]}/{d[5:7]}/{d[0:4]}" if len(d) >= 10 else d  # noqa: E731
            span = _fd(_d1) if single else f"{_fd(_d1)} - {_fd(_d2)}"
            _xl_table("Walk-ins vs Bills - Store-wise",
                      f"{span} | Conversion = actual bills / walk-in groups logged by the store | Footfall = people in those groups | Without bill = groups that left without buying | >=60% strong, 30-60% watch, <30% alert",
                      ["Store", "Footfall", "Walk-in groups", "Bills", "Conversion", "Without bill"] + (["Peak hour"] if single else []),
                      wi_rows, "0F766E", "F0FDFA", total_row=tot_line)
    except Exception as _xw:
        logger.warning(f"export-report: excel walk-in block failed: {_xw}")

    _use_sheet("Branches")

    # Branch-wise Gold Purity Breakdown
    if branch_gold_purity:
        row += 1
        ws.cell(row=row, column=1, value="Branch-wise Gold Purity Breakdown").font = Font(bold=True, size=12)
        row += 1
        for branch_name in sorted(branch_gold_purity.keys()):
            purities = branch_gold_purity[branch_name]
            total_br_gold = sum(v.get("net_amount", 0) for v in purities.values() if isinstance(v, dict))
            ws.cell(row=row, column=1, value=branch_name).font = Font(bold=True, size=10, color="8B1A3A")
            row += 1
            for c, h in enumerate(["Purity", "Net Amount", "Weight (gm)", "Bills", "%", "Making GP", "Stone GP", "Total GP", "Gold GP %"], 1):
                cell = ws.cell(row=row, column=c, value=h)
                cell.font = Font(bold=True, color="FFFFFF", size=9)
                cell.fill = gold_fill
                cell.border = thin_border
            row += 1
            for purity, v in sorted(purities.items(), key=lambda x: -(x[1].get("net_amount", 0) if isinstance(x[1], dict) else 0)):
                if purity == "OTHER" or not isinstance(v, dict):
                    continue
                pct = (v.get("net_amount", 0) / total_br_gold * 100) if total_br_gold > 0 else 0
                _btp = v.get("total_profit")
                if _btp is None:
                    _btp = (v.get("making_profit", 0) or 0) + (v.get("stone_profit", 0) or 0)
                ws.cell(row=row, column=1, value=purity).border = thin_border
                c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('net_amount', 0))}"); c2.border = thin_border; c2.alignment = right_align
                c3 = ws.cell(row=row, column=3, value=f"{v.get('gross_wt', 0):,.3f}"); c3.border = thin_border; c3.alignment = right_align
                c4 = ws.cell(row=row, column=4, value=str(v.get("bills", 0))); c4.border = thin_border; c4.alignment = right_align
                c5 = ws.cell(row=row, column=5, value=f"{pct:.1f}%"); c5.border = thin_border; c5.alignment = right_align
                c6 = ws.cell(row=row, column=6, value=f"AED {_fmt(v.get('making_profit', 0))}"); c6.border = thin_border; c6.alignment = right_align
                c7 = ws.cell(row=row, column=7, value=f"AED {_fmt(v.get('stone_profit', 0))}"); c7.border = thin_border; c7.alignment = right_align
                c8 = ws.cell(row=row, column=8, value=f"AED {_fmt(_btp)}"); c8.border = thin_border; c8.alignment = right_align
                c9 = ws.cell(row=row, column=9, value=_gold_gp_pct_xl(v)); c9.border = thin_border; c9.alignment = right_align
                _style_gold_gp_cell(c9, v, purity)
                row += 1
            row += 1

    # Branch-wise Studded Article Breakdown
    if branch_studded_articles:
        row += 1
        ws.cell(row=row, column=1, value="Branch-wise Studded Breakdown").font = Font(bold=True, size=12)
        row += 1
        studded_hdr_fill = PatternFill(start_color="7C3AED", end_color="7C3AED", fill_type="solid")
        for branch_name in sorted(branch_studded_articles.keys()):
            articles = branch_studded_articles[branch_name]
            total_br_stud = sum(v.get("net_amount", 0) for v in articles.values() if isinstance(v, dict))
            ws.cell(row=row, column=1, value=branch_name).font = Font(bold=True, size=10, color="7C3AED")
            row += 1
            for c, h in enumerate(["Category", "Net Amount", "Weight (gm)", "Bills", "%"], 1):
                cell = ws.cell(row=row, column=c, value=h)
                cell.font = Font(bold=True, color="FFFFFF", size=9)
                cell.fill = studded_hdr_fill
                cell.border = thin_border
            row += 1
            for art, v in sorted(articles.items(), key=lambda x: -(x[1].get("net_amount", 0) if isinstance(x[1], dict) else 0)):
                if not isinstance(v, dict):
                    continue
                pct = (v.get("net_amount", 0) / total_br_stud * 100) if total_br_stud > 0 else 0
                ws.cell(row=row, column=1, value=art).border = thin_border
                c2 = ws.cell(row=row, column=2, value=f"AED {_fmt(v.get('net_amount', 0))}"); c2.border = thin_border; c2.alignment = right_align
                c3 = ws.cell(row=row, column=3, value=f"{v.get('gross_wt', 0):,.3f}"); c3.border = thin_border; c3.alignment = right_align
                c4 = ws.cell(row=row, column=4, value=str(v.get("bills", 0))); c4.border = thin_border; c4.alignment = right_align
                c5 = ws.cell(row=row, column=5, value=f"{pct:.1f}%"); c5.border = thin_border; c5.alignment = right_align
                row += 1
            row += 1

    # Footer — v213.8 (19/05/2026): Asia/Dubai (UTC+04:00) instead of UTC
    # so timestamps match the directors' local clock in UAE.
    _dubai_label = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')
    _sheet_rows[ws.title] = row
    for _w in wb.worksheets:
        _w.cell(row=_sheet_rows.get(_w.title, _w.max_row) + 1, column=1,
                value=f"Generated on {_dubai_label} | Nishka One").font = Font(size=8, color="94A3B8")

    # ── pt.112 — Finance-friendly NUMERIC cells ─────────────────────────────
    # Convert display strings ("AED 1,234.56", "5.000 gm", "63.5%", "1,234")
    # into REAL numbers + an Excel number-format so finance can SUM / FILTER /
    # pivot the columns directly. Leading-zero identifiers (e.g. "012") stay as
    # text. Runs once over the finished sheet, leaving all table-building code
    # above untouched.
    import re as _re
    _re_money = _re.compile(r'^AED\s+(-?[\d,]+(?:\.\d+)?)$')
    _re_wt = _re.compile(r'^(-?[\d,]+(?:\.\d+)?)\s*gm$')
    _re_pct = _re.compile(r'^(-?\d+(?:\.\d+)?)\s*%$')
    _re_plain = _re.compile(r'^-?\d{1,3}(?:,\d{3})*(?:\.\d+)?$|^-?\d+(?:\.\d+)?$')
    for _r in (c for _w in wb.worksheets for c in _w.iter_rows()):
        for _cell in _r:
            _v = _cell.value
            if not isinstance(_v, str) or not _v:
                continue
            m = _re_money.match(_v)
            if m:
                _cell.value = float(m.group(1).replace(',', ''))
                _cell.number_format = '"AED" #,##0.00'
                continue
            m = _re_wt.match(_v)
            if m:
                _cell.value = float(m.group(1).replace(',', ''))
                _cell.number_format = '#,##0.000" gm"'
                continue
            m = _re_pct.match(_v)
            if m:
                _cell.value = float(m.group(1)) / 100.0
                _cell.number_format = '0.0%'
                continue
            if _re_plain.match(_v):
                _stripped = _v.replace(',', '').lstrip('-')
                if len(_stripped) > 1 and _stripped[0] == '0' and not _stripped.startswith('0.'):
                    continue  # keep leading-zero codes (e.g. employee "012") as text
                _cell.value = float(_v.replace(',', ''))
                _cell.number_format = '#,##0.###'
                continue

    # Auto-width columns (every tab)
    for _w in wb.worksheets:
        for col_cells in _w.columns:
            max_len = 0
            col_letter = col_cells[0].column_letter
            for cell in col_cells:
                if cell.value:
                    max_len = max(max_len, len(str(cell.value)))
            _w.column_dimensions[col_letter].width = min(max_len + 3, 30)

    buf = io.BytesIO()
    # Apply Nishka branding to all sheets before save
    try:
        from helpers.excel_branding import brand_all_sheets
        brand_all_sheets(wb, title=f"Sales Report — {period_info.get('label', '')}", subtitle="Nishka Jewellery · UAE", span_cols=max(max(_w.max_column for _w in wb.worksheets), 10))
    except Exception:
        pass
    wb.save(buf)
    buf.seek(0)

    filename_raw = f"Sales_Report_{period_info.get('label', 'report').replace(' ', '_')}.xlsx"
    # v213.34 (19/05/2026): strip non-ASCII characters so HTTP
    # Content-Disposition header stays Latin-1 safe. Without this, range
    # labels like "01/05/2026 → 17/05/2026" (note the "→" arrow) blew up
    # the response with `'latin-1' codec can't encode character`. The PDF
    # path has had this guard since v210; the Excel path was missing it.
    filename = filename_raw.encode("ascii", "ignore").decode("ascii")
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )




@router.post("/v2/export-report-async", status_code=202)
async def export_sales_report_async(
    employee_id: str = Query(...),
    format: str = Query("pdf", description="pdf or excel"),
    lite: bool = Query(False),
    body: dict = Body(...),
):
    """Queue a sales-report generation job and email the result.

    Returns immediately (HTTP 202) with `{job_id, status, recipient_email}`.
    The actual work happens in an `asyncio.create_task` so the HTTP request
    doesn't sit blocked on the 30-second Render free-tier wall clock."""
    import uuid as _uuid
    import io as _io

    # ---- 1. AuthZ — same permission as the sync export endpoint ----------
    from helpers.permissions import verify_sales_export
    if not await verify_sales_export(employee_id):
        raise HTTPException(status_code=403, detail="Export permission required for Sales Dashboard")

    # ---- 2. Resolve recipient email --------------------------------------
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "email": 1, "name": 1, "personal_email": 1},
    )
    if not user:
        raise HTTPException(status_code=404, detail=f"User {employee_id} not found")
    recipient = (user.get("email") or user.get("personal_email") or "").strip()
    if not recipient or "@" not in recipient:
        raise HTTPException(
            status_code=400,
            detail=(
                "Your profile has no email on file — open Profile → Edit and "
                "add one so we can send the report there."
            ),
        )

    # ---- 3. Persist the job row ------------------------------------------
    job_id = f"EXP-{_uuid.uuid4().hex[:10].upper()}"
    job_doc = {
        "job_id": job_id,
        "employee_id": employee_id,
        "employee_name": user.get("name"),
        "format": format,
        "lite": bool(lite),
        "recipient_email": recipient,
        "status": "queued",
        "queued_at": datetime.now(timezone.utc).isoformat(),
        "started_at": None,
        "completed_at": None,
        "error": None,
        "filename": None,
        "size_bytes": 0,
    }
    await db["export_jobs"].insert_one(job_doc)

    # ---- 4. Kick off the background task ---------------------------------
    async def _run_job():
        try:
            await db["export_jobs"].update_one(
                {"job_id": job_id},
                {"$set": {"status": "running", "started_at": datetime.now(timezone.utc).isoformat()}},
            )

            # Reuse the existing sync handler — it returns a StreamingResponse
            # wrapping a BytesIO. We consume the body_iterator to get raw bytes.
            from starlette.responses import StreamingResponse  # noqa: F401
            resp = await export_sales_report(
                employee_id=employee_id, format=format, lite=lite, body=body,
            )
            # Drain the iterator (it yields BytesIO directly when no async)
            buf = _io.BytesIO()
            async for chunk in resp.body_iterator:
                if isinstance(chunk, (bytes, bytearray)):
                    buf.write(chunk)
                elif isinstance(chunk, str):
                    buf.write(chunk.encode())
                else:
                    # BytesIO returned directly by some StreamingResponse forms
                    try:
                        buf.write(chunk.read())
                    except Exception:
                        pass
            file_bytes = buf.getvalue()

            # Extract filename + mime from the Content-Disposition / media type.
            cd = resp.headers.get("Content-Disposition", "")
            fname = ""
            if 'filename="' in cd:
                fname = cd.split('filename="', 1)[1].rstrip('"')
            if not fname:
                ext = "xlsx" if format == "excel" else "pdf"
                fname = f"Sales_Report.{ext}"
            mime = resp.media_type or (
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                if format == "excel" else "application/pdf"
            )

            # ---- 5. Email the file ---------------------------------------
            from routes.email_service import send_email_with_attachment
            label = (body.get("period_info") or {}).get("label") or ""
            subj = f"Sales report — {label or fname}".strip()
            preview_lines = []
            kpi = body.get("kpi") or {}
            for key, label_txt in [
                ("turnover_net", "Total Turnover (Net)"),
                ("gold_turnover", "Gold Turnover"),
                ("studded_turnover", "Studded Turnover"),
                ("total_pieces", "Total Pieces"),
            ]:
                v = kpi.get(key)
                if v is not None:
                    preview_lines.append(f"<li><b>{label_txt}:</b> {v}</li>")
            html = (
                f"<p>Hi {user.get('name', employee_id)},</p>"
                f"<p>Your Sales report is attached as <code>{fname}</code>"
                + (f" for the period <b>{label}</b>" if label else "") + ".</p>"
                + (f"<ul>{''.join(preview_lines)}</ul>" if preview_lines else "")
                + "<p>This was generated in the background because the file took longer than "
                "the 30-second download budget. Next time, you can also click "
                "<b>Download PDF/Excel</b> directly for an instant download.</p>"
                "<p style='color:#999;font-size:11px'>Nishka One automated export · "
                f"job <code>{job_id}</code></p>"
            )

            result = await send_email_with_attachment(
                to_emails=[recipient],
                subject=subj,
                html_body=html,
                attachment_bytes=file_bytes,
                attachment_filename=fname,
                attachment_mime=mime,
            )

            if result.get("success"):
                await db["export_jobs"].update_one(
                    {"job_id": job_id},
                    {"$set": {
                        "status": "delivered",
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                        "filename": fname,
                        "size_bytes": len(file_bytes),
                    }},
                )
            else:
                await db["export_jobs"].update_one(
                    {"job_id": job_id},
                    {"$set": {
                        "status": "email_failed",
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                        "error": result.get("error") or "SMTP rejected the message",
                        "filename": fname,
                        "size_bytes": len(file_bytes),
                    }},
                )
        except HTTPException as he:
            await db["export_jobs"].update_one(
                {"job_id": job_id},
                {"$set": {
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error": f"HTTP {he.status_code}: {he.detail}",
                }},
            )
        except Exception as e:
            import traceback as _tb
            logger.error(f"async export job {job_id} crashed: {e}\n{_tb.format_exc()}")
            await db["export_jobs"].update_one(
                {"job_id": job_id},
                {"$set": {
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error": f"{type(e).__name__}: {str(e)[:300]}",
                }},
            )

    asyncio.create_task(_run_job())

    return {
        "job_id": job_id,
        "status": "queued",
        "recipient_email": recipient,
        "format": format,
        "lite": bool(lite),
        "estimated_seconds": 90 if format == "pdf" and not lite else 30,
    }


@router.get("/v2/export-job/{job_id}")
async def get_export_job_status(job_id: str):
    """Poll job state. Useful when the UI wants a live status pill."""
    doc = await db["export_jobs"].find_one({"job_id": job_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return doc


@router.get("/v2/export-jobs")
async def list_export_jobs(
    employee_id: str = Query(..., description="Caller's employee_id — only their own jobs are returned"),
    limit: int = Query(20, ge=1, le=100),
):
    """Returns the caller's recent export jobs so the UI can show a small
    history widget ('Last 5 exports') under the Email button."""
    rows = await db["export_jobs"].find(
        {"employee_id": employee_id},
        {"_id": 0},
        sort=[("queued_at", -1)],
    ).to_list(limit)
    return {"employee_id": employee_id, "count": len(rows), "jobs": rows}



# ============================================================================
# /v2/export-report-direct — GET-based download, bypasses POST body entirely
# ============================================================================
# Built 13/05/2026 after the user repeatedly hit "Network Error" trying to
# download PDFs on production. The POST flow uploads ~17KB of dashboard
# state which can fail at the edge proxy (CORS preflight, browser-specific
# fetch quirks, residential ISP blocks, etc).
#
# This endpoint accepts ONLY query params, re-fetches dashboard data
# server-side using the SAME aggregation as /v2/dashboard, and returns the
# PDF/Excel directly with Content-Disposition. The frontend just navigates
# `window.location.href = url` — no axios, no fetch, no CORS preflight,
# nothing the browser can choke on. Same machinery the browser uses to
# download every image on every website ever.
@router.get("/v2/export-report-direct")
async def export_sales_report_direct(
    employee_id: str = Query(...),
    format: str = Query("pdf", description="pdf or excel"),
    year: int = Query(...),
    month: int = Query(0, ge=0, le=12, description="0 = full year"),
    branches: Optional[str] = Query(None, description="Comma-separated branch ids; omit for all"),
    article_type: Optional[str] = Query(None, description="Comma-separated article codes (GJW,GCGB,DJW,PRJW,UDJW,PTJW); omit for all. Must mirror the on-screen filter so the PDF and the dashboard agree."),
    lite: bool = Query(False),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD — when set, period=custom and only that range is loaded (memory-friendly on Render free tier)"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD — paired with from_date"),
    refresh: bool = Query(False, description="Set true to skip the 5-min server cache and force a fresh build"),
):
    from helpers.permissions import verify_sales_export
    if not await verify_sales_export(employee_id):
        raise HTTPException(status_code=403, detail="Export permission required for Sales Dashboard")

    # ---- 5-minute server-side cache --------------------------------------
    # User asked for "make the 2nd download instant". We cache the assembled
    # bytes keyed on every request param; on hit, we skip the dashboard
    # aggregation AND the PDF generation entirely (the two heavy steps).
    # Cache is bypassed when ?refresh=1 so directors can force a fresh
    # build after a target/invoice upload.
    from helpers.ttl_cache import make_key, cache_get, cache_set
    cache_key = make_key(
        "export_direct_v2", employee_id, format, year, month,
        branches or "", article_type or "", lite, from_date or "", to_date or "",
    )
    if not refresh:
        cached = cache_get(cache_key)
        if cached is not None:
            content_bytes, media_type, filename = cached
            import io as _io_cached
            return StreamingResponse(
                _io_cached.BytesIO(content_bytes),
                media_type=media_type,
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "X-Cache": "HIT",
                },
            )

    content_bytes, media_type, filename = await build_export_direct(
        employee_id=employee_id, format=format, year=year, month=month,
        branches=branches, article_type=article_type, lite=lite,
        from_date=from_date, to_date=to_date,
    )
    # Cache the produced bytes so the next click on the same URL within
    # 5 min is instant (no aggregation, no PDF gen). Only cache reasonably-
    # sized files (<5 MB) — guards against surprise giant PDFs eating the
    # cache budget.
    if len(content_bytes) <= 5 * 1024 * 1024:
        cache_set(cache_key, (content_bytes, media_type, filename))
    import io as _io_fresh
    return StreamingResponse(
        _io_fresh.BytesIO(content_bytes),
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Cache": "MISS",
        },
    )


async def build_export_direct(
    employee_id: str,
    format: str = "pdf",
    year: int = None,
    month: int = 0,
    branches: Optional[str] = None,
    article_type: Optional[str] = None,
    lite: bool = False,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    label_override: Optional[str] = None,
    benchmark_overlay: bool = True,
) -> tuple:
    """pt.298 — THE single Sales Report builder. Returns (bytes, media_type, filename).

    Used by `/v2/export-report-direct` (the app's Download PDF / Excel in the
    Sales & Turnover breakdown) AND by `scheduled_reports.build_pdf_for_job`
    (WhatsApp / e-mail Daily Sales report) so both produce the SAME report —
    same sections, same maths — for the same period + branch scope.

    `label_override`  — cover label (scheduled jobs pass "Daily Sales · <scope> · DD/MM/YYYY").
    `benchmark_overlay` — False for scheduled store-scoped sends so a store
    director's PDF never carries the whole-company trend overlay."""
    import gc as _gc
    if year is None:
        _anchor = (to_date or from_date or "")[:4]
        from datetime import date as _d0
        year = int(_anchor) if _anchor.isdigit() else _d0.today().year
    month = month or 0

    # 1. Resolve the period — same chain the mobile uses.
    #    When the caller passes from_date+to_date we use period=custom so the
    #    underlying aggregation only loads invoices for that range. This
    #    massively cuts the RAM peak (previously we loaded the FULL month
    #    even when the user had filtered the dashboard to a single day,
    #    which is what was OOM-killing the Render free-tier instance →
    #    502 Bad Gateway on every "Download PDF" click).
    if from_date and to_date:
        period = "custom"
    else:
        period = "month" if month and month > 0 else "year"
    branch_list = [b.strip() for b in (branches or "").split(",") if b.strip()] or None

    # v211.4 (16/05/2026): pass the multi-branch filter through verbatim.
    # The original `branch_list[0] if len == 1 else None` silently dropped
    # multi-branch selections — so when a user with access to multiple
    # branches selected 2 in the UI, the PDF download endpoint forwarded
    # `branch=None` to `get_dashboard_v2`, which then defaulted to that
    # user's *full* allowed-branch set (= ALL branches for an admin) and
    # produced a "Branches: All (4 branches)" PDF even though the user
    # only asked for 2.
    # `get_dashboard_v2` already supports comma-separated multi-branch
    # input (see the `branch.split(",")` handling at line ~2421), so we
    # just forward the raw branches string here.
    dashboard_resp = await get_dashboard_v2(
        employee_id=employee_id,
        period=period,
        year=year,
        month=month if month and month > 0 else None,
        from_date=from_date,
        to_date=to_date,
        branch=",".join(branch_list) if branch_list else None,
        article_type=article_type,
    )

    # v211.4 (16/05/2026): Defence-in-depth on branch scoping. If the caller
    # asked for branches outside their allowed set, `get_dashboard_v2`
    # returns `{"access": "none", "reason": "..."}` instead of normal data.
    # Surface that as a 403 here — otherwise we'd silently build an empty
    # PDF labelled "Branches: All", which is confusing and looks broken.
    # The frontend picker already prevents this case (it only shows
    # branches the user can access), so a 403 only fires for tampered
    # clients / direct URL hits.
    if (dashboard_resp or {}).get("access") == "none":
        raise HTTPException(
            status_code=403,
            detail=dashboard_resp.get("reason") or "No access to the selected branch(es)",
        )

    # v211.6 (16/05/2026): if the caller passed an article filter, expose
    # it on period_info so the PDF cover can render an "Articles:" line
    # right under the "Branches:" line — gives directors at-a-glance
    # confirmation that the PDF respects the same filter they applied on
    # the dashboard (was previously silently ignored — P0 bug).
    article_list = [a.strip().upper() for a in (article_type or "").split(",") if a.strip()]

    # v211.7 (16/05/2026): user-reported — "IF I SELECT CUSTOM DATE OR MONTH
    # OR YEAR, I WANT DATE RANGE IN PDF AND EXCEL. IF LATEST MONTH MEANS IT
    # SHOULD SHOW DATE TILL LAST UPDATED, THE SAME THING APPLIES TO YEAR".
    # Previously `period_text` was empty for Month/Year mode because the
    # frontend only sends `from_date`/`to_date` for Custom. Now we derive
    # the correct range here on the backend so every PDF/Excel cover
    # shows the actual period covered.
    import calendar as _cal
    from datetime import date as _date
    _today = _date.today()
    _last_dd = dashboard_resp.get("last_data_date") or ""

    def _clamp_to_last_data_date(default_iso: str) -> str:
        """Return last_data_date if the default end-date overshoots reality.
        For current month/year the report should end at the most recent
        invoice we have on file, not the calendar end-of-period — otherwise
        the user is misled into thinking they had zero sales on days that
        simply haven't synced yet."""
        if not _last_dd:
            return default_iso
        try:
            d_default = _date.fromisoformat(default_iso)
            d_last = _date.fromisoformat(_last_dd[:10])
            return _last_dd[:10] if d_last < d_default else default_iso
        except Exception:
            return default_iso

    # v213.16 (19/05/2026): user-facing period labels use shared
    # DD/MM/YYYY helpers — see /app/memory/DEV_CONVENTIONS.md rule #1.
    from helpers.date_format import fmt_range as _fmt_range
    _period_label = ""
    _period_from = ""
    _period_to = ""
    if period == "custom" and from_date and to_date:
        _period_from = from_date
        _period_to = to_date
        _period_label = _fmt_range(from_date, to_date)   # "01/05/2026 → 17/05/2026"
    elif period == "month" and month and 1 <= month <= 12:
        _last_day = _cal.monthrange(year, month)[1]
        _period_from = f"{year:04d}-{month:02d}-01"
        _eom = f"{year:04d}-{month:02d}-{_last_day:02d}"
        _period_to = _clamp_to_last_data_date(_eom)
        _period_label = f"{_cal.month_name[month]} {year}"
    else:  # year
        _period_from = f"{year:04d}-01-01"
        _eoy = f"{year:04d}-12-31"
        _period_to = _clamp_to_last_data_date(_eoy)
        _period_label = f"{year}"

    # 3. Build the same body shape `export_sales_report` expects.
    body = {
        "kpi": {
            **(dashboard_resp.get("kpi") or {}),
            "article_breakdown": dashboard_resp.get("article_breakdown") or [],
        },
        "period_info": {
            **(dashboard_resp.get("period_info") or {}),
            # v210 (15/05/2026): explicitly thread the user's date range
            # into period_info so the Targets section can pass it to
            # /branch-targets/comprehensive. Without this the period_info
            # arrived empty (`get_dashboard_v2` returns it as null) and
            # the Targets table still showed full-month MTD actuals which
            # contradicted the header KPI tile for the same period.
            "period": period,
            # v211.7: always populate date_from/date_to and label so the
            # PDF/Excel cover renders "<Label> (DD/MM/YYYY to DD/MM/YYYY)"
            # in every mode (custom/month/year). Current periods clamp to
            # last_data_date — historical periods use calendar end-dates.
            "label": label_override or _period_label,
            "date_from": _period_from,
            "date_to": _period_to,
            "last_data_date": _last_dd,
            "branches_selected": [b.get("branch") for b in (dashboard_resp.get("branch_breakdown") or [])],
            "articles_selected": article_list,
            # v213.39 (20/05/2026): True iff the user EXPLICITLY passed a
            # branch / article filter on this request — separate from the
            # user's natural role-scope. The PDF cover trend uses this to
            # decide whether to draw the "group benchmark" overlay line.
            # We cannot just count `branches_selected` because Director 098
            # (role-scope = HAMDAN only) always has 1 branch in that list,
            # which would falsely flag every export as filtered.
            "user_filter_active": (bool(branch_list) or bool(article_list)) and benchmark_overlay,
            # v213.40 (20/05/2026): partial-month detection. True when the
            # selected range falls entirely WITHIN a single calendar month
            # AND doesn't start on the 1st (i.e., the user picked a
            # specific day or sub-month range, not a natural month-to-date).
            # The PDF Targets section uses this to insert a "DTD" row above
            # MTD and recompute MTD as the natural 1st-of-month → date_to
            # so the table no longer mislabels a single-day total as MTD.
            "is_partial_month": (
                _period_from and _period_to
                and _period_from[:7] == _period_to[:7]
                and not _period_from.endswith("-01")
            ),
            # pt.453 — the range crosses a month boundary (30/10 → 01/11): the Targets section shows a DTD row for
            # the whole range with each month's target pro-rated by its own days, MTD = natural month of date_to.
            "is_multi_month": bool(_period_from and _period_to and _period_from[:7] != _period_to[:7]),
        },
        "branch_breakdown": dashboard_resp.get("branch_breakdown") or [],
        "salespeople": dashboard_resp.get("salespeople") or [],
        "branch_gold_purity": dashboard_resp.get("branch_gold_purity") or {},
        "branch_studded_articles": dashboard_resp.get("branch_studded_articles") or {},
    }
    # Free the dashboard_resp reference before PDF gen — every byte counts
    # on the 512 MB Render instance.
    dashboard_resp = None
    _gc.collect()

    # 4. Delegate to the existing sync export. It runs CPU-bound work in a
    #    thread pool (`asyncio.to_thread`) so the event loop stays unblocked.
    try:
        resp = await export_sales_report(
            employee_id=employee_id, format=format, lite=lite, body=body,
        )
        chunks = []
        async for chunk in resp.body_iterator:
            chunks.append(
                chunk if isinstance(chunk, (bytes, bytearray)) else chunk.encode("utf-8")
            )
        content_bytes = b"".join(chunks)
        chunks = None
        media_type = resp.media_type or (
            "application/pdf" if format == "pdf"
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        disp = resp.headers.get("content-disposition", "")
        import re as _re
        m = _re.search(r'filename="([^"]+)"', disp)
        filename = m.group(1) if m else f"report.{format}"
        return content_bytes, media_type, filename
    finally:
        # Drop large local refs ASAP so the next request doesn't OOM.
        body = None
        _gc.collect()



# ============================================================================
# /sales-dashboard/incentive-audit-pdf — GET-based PDF for the audit page
# ============================================================================
@router.get("/incentive-audit-pdf")
async def incentive_audit_pdf(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: Optional[str] = Query(None),
    min_topup_aed: float = Query(0.5, ge=0),
    employee_id: Optional[str] = Query(None),
):
    """Renders the Incentive Audit page as a downloadable PDF. Same data,
    same threshold, just paginated rows + a summary KPI strip up top."""
    from helpers.pdf_table import generate_table_pdf
    from starlette.responses import Response

    data = await incentive_audit(
        year=year, month=month, branch=branch, min_topup_aed=min_topup_aed,
        employee_id=employee_id,
    )
    summary = data.get("summary") or {}
    salespeople = data.get("salespeople") or []
    label = datetime(year, month, 1).strftime("%B %Y")

    kpis = [
        ("Salespeople / Recipients", f"{summary.get('salespeople_count', 0)}"),
        ("Total Direct Top-up (AED)", f"{(summary.get('total_topup_owed') or 0):,.2f}"),
        ("Total Pool Top-up (AED)", f"{(summary.get('total_pool_topup_owed') or 0):,.2f}"),
        ("Total Pieces", f"{summary.get('total_pieces_credited', 0)}"),
    ]
    columns = ["#", "Employee", "ID", "Branch", "Target", "Sales", "GP",
               "Ach%", "Pcs", "Direct", "Top-up", "Pool T/up", "Full Pool"]
    from reportlab.platypus import Paragraph as _RLPara
    from reportlab.lib.styles import ParagraphStyle as _RLStyle
    _name_style = _RLStyle("wf_name_aud", fontName="Helvetica", fontSize=8, leading=9, textColor="#111827")
    rows = []
    for i, p in enumerate(salespeople, start=1):
        _nm = (p.get("name") or "")[:28]
        # v213.232 — inline cross-branch ("transfer") note under the employee.
        _note = _cross_branch_note(p)
        _name_cell = _RLPara(f"{_nm}{_note}", _name_style) if _note else _nm
        rows.append([
            i,
            _name_cell,
            p.get("employee_id") or "—",
            (p.get("branch") or "")[:8],
            float(p.get("target_amount") or 0),
            float(p.get("total_sales") or 0),
            float(p.get("total_gp") or 0),
            f"{p.get('achievement_pct') or 0:.0f}%",
            int(p.get("total_pieces") or 0),
            float(p.get("direct_now") or 0),
            float(p.get("topup_owed") or 0),
            float(p.get("pool_topup_owed") or 0),
            float(p.get("full_pool_share") or 0),
        ])
    pdf_bytes = await asyncio.to_thread(
        generate_table_pdf,
        title="Incentive Audit — Top-up Owed + Full Monthly Pool Share",
        columns=columns,
        rows=rows,
        period_label=f"{label}" + (f" · {branch}" if branch else ""),
        summary_kpis=kpis,
        col_widths=[7, 38, 13, 14, 21, 22, 20, 11, 11, 20, 20, 22, 24],
        landscape_mode=True,
        note=(
            "One sheet for Accounts. Top-up = pre-fix vs post-fix DIRECT take after the "
            "pcs/pieces bug was patched on 08/05/2026. Pool T/up = the retroactive pool "
            "portion of that same correction (distributed to configured recipients). "
            "Full Pool = each recipient's FULL monthly pool share from the Payout Sheet. "
            "Pool recipients with no direct sales appear with a 0 direct top-up."
        ),
    )
    fname = f"incentive_audit_{year}-{month:02d}.pdf"
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ============================================================================
# /sales-dashboard/top-salespeople-pdf — GET-based PDF for the leaderboard
# ============================================================================
@router.get("/top-salespeople-pdf")
async def top_salespeople_pdf(
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None, ge=0, le=12),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    sort_by: str = Query("gp"),
    limit: int = Query(25, ge=1, le=200),
    branch: Optional[str] = Query(None),
    employee_id: Optional[str] = Query(None),
):
    """Renders the cross-branch Top Salespeople leaderboard as a PDF."""
    from helpers.pdf_table import generate_table_pdf
    from helpers.date_format import fmt_range, fmt_date  # v213.52 — canonical DD/MM/YYYY
    from starlette.responses import Response

    data = await top_salespeople_leaderboard(
        year=year, month=month, start_date=start_date, end_date=end_date,
        sort_by=sort_by, limit=limit, branch=branch, employee_id=employee_id,
    )
    rows_in = data.get("results") or []
    total_sales = sum(r.get("total_sales") or 0 for r in rows_in)
    total_gp = sum(r.get("total_gp") or 0 for r in rows_in)
    # v213.52 — Period rendered via the canonical UAE DD/MM/YYYY helper
    # so PDFs NEVER show ISO again. User reported this exact PDF.
    period_label = fmt_range(data.get('date_from'), data.get('date_to'))
    kpis = [
        ("# Salespeople", f"{len(rows_in)}"),
        ("Total Sales (AED)", f"{total_sales:,.0f}"),
        ("Total GP (AED)", f"{total_gp:,.0f}"),
        ("Window", period_label),
        ("Ranked by", sort_by.upper()),
    ]
    columns = ["Rank", "Name", "ID", "Branch", "Sales", "GP", "GP %",
               "Pieces", "Bills"]
    from reportlab.platypus import Paragraph as _RLPara
    from reportlab.lib.styles import ParagraphStyle as _RLStyle
    _name_style = _RLStyle("wf_name_top", fontName="Helvetica", fontSize=8, leading=9, textColor="#111827")
    rows = []
    for r in rows_in:
        # v213.52 — Trim long names to first two whitespace tokens
        # ("name for only 2 words" per user mandate).
        _nm = (r.get("name") or "").strip()
        _short = (" ".join(_nm.split()[:2]) if _nm else "")[:30]
        # v213.232 — inline cross-branch ("transfer") note under the name when the
        # seller rang bills outside their home branch this period; else plain name.
        _note = _cross_branch_note(r)
        _name_cell = _RLPara(f"{_short}{_note}", _name_style) if _note else _short
        rows.append([
            r.get("rank"),
            _name_cell,
            r.get("employee_id") or "—",
            (r.get("primary_branch") or "")[:10],
            float(r.get("total_sales") or 0),
            float(r.get("total_gp") or 0),
            f"{r.get('gp_pct') or 0:.2f}%",
            int(r.get("total_pieces") or 0),
            int(r.get("total_bills") or 0),
        ])
    pdf_bytes = await asyncio.to_thread(
        generate_table_pdf,
        title=f"Top Salespeople — Company-wide ({sort_by.upper()} ranking)",
        columns=columns,
        rows=rows,
        period_label=period_label,
        summary_kpis=kpis,
        col_widths=[15, 55, 18, 22, 25, 22, 15, 15, 15],
        landscape_mode=True,
        note=f"Top {len(rows)} salespeople ranked by {sort_by}. "
             f"GP % = total_gp / total_sales × 100.",
    )
    fname = f"top_salespeople_{(data.get('date_from') or '').replace('-','')}_{sort_by}.pdf"
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ============ EXPORT-SCOPE PRESETS (v213.44 — cross-device sync) ============
#
# Stores up to 3 saved export-scope presets per user so the chips a
# director created in the PDF download modal follow them across web →
# iOS → Android. Previously the presets lived ONLY in AsyncStorage
# (v213.43) so they were per-device.
#
# Storage: single document per employee in `export_scope_presets`
# keyed by `employee_id`. Document shape:
#   {
#     "employee_id": "001",
#     "presets": [
#       {"id": "...", "label": "HAMDAN · GJW",
#        "branches": ["HAMDAN"], "articles": ["GJW"]},
#        ... (max 3)
#     ],
#     "updated_at": "<iso>"
#   }
#
# The MAX 3 cap is enforced server-side so a misbehaving client can't
# bloat the document.

_EXPORT_PRESETS_COL = "export_scope_presets"


@router.get("/export-presets/{employee_id}")
async def get_export_presets(employee_id: str):
    """Return the saved export-scope presets for the given user.
    Always returns a list (possibly empty) so the client can render
    immediately without needing to handle a missing-document case."""
    doc = await db[_EXPORT_PRESETS_COL].find_one(
        {"employee_id": employee_id}, {"_id": 0}
    )
    if not doc:
        return {"employee_id": employee_id, "presets": []}
    return {
        "employee_id": employee_id,
        "presets": doc.get("presets", []) or [],
        "updated_at": doc.get("updated_at"),
    }


@router.put("/export-presets/{employee_id}")
async def put_export_presets(employee_id: str, body: dict = Body(...)):
    """Upsert the user's saved presets. Client sends the WHOLE list
    (max 3); the server trims to 3, validates the shape and persists.

    Validation rules (kept light — these are tiny user-defined chips):
      • `presets` must be a list (or absent → treated as [])
      • each entry must carry string `id`, string `label`, and list
        `branches` + list `articles` (each entry coerced to str)
      • silently drops any entry that fails validation rather than 422-ing
        the whole save (so a corrupt local entry can't lock the user out
        of the feature)
    """
    incoming = body.get("presets") or []
    if not isinstance(incoming, list):
        raise HTTPException(status_code=400, detail="`presets` must be a list")

    clean: list[dict] = []
    for p in incoming[:3]:  # server-side cap
        if not isinstance(p, dict):
            continue
        try:
            cleaned = {
                "id": str(p.get("id") or "").strip(),
                "label": str(p.get("label") or "").strip()[:60],
                "branches": [str(b).strip() for b in (p.get("branches") or []) if str(b).strip()],
                "articles": [str(a).strip() for a in (p.get("articles") or []) if str(a).strip()],
            }
            if not cleaned["id"] or not cleaned["label"]:
                continue
            clean.append(cleaned)
        except Exception:
            # drop the malformed entry but keep saving the rest
            continue

    now_iso = datetime.now(timezone.utc).isoformat()
    await db[_EXPORT_PRESETS_COL].update_one(
        {"employee_id": employee_id},
        {"$set": {
            "employee_id": employee_id,
            "presets": clean,
            "updated_at": now_iso,
        }},
        upsert=True,
    )
    return {"employee_id": employee_id, "presets": clean, "updated_at": now_iso}


