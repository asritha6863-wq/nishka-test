"""Single source of truth for the Gold GP MongoDB aggregation expression.

Keeping this in one place prevents drift the next time GP semantics change.
Both `routes/sales_dashboard.py` and `routes/reports.py` import from here.

User's GP formula (gold — both jewellery GJW and coins/bars GCGB):
    GP = (Collected Making Amount − Making Cost) + (Stone Charge − Stone Cost)

This matches the Excel source-of-truth (Karama Gold GP = AED 4,262 on
11/05/2026 = GJW formula 2,048 + GCGB formula 2,214) and the KPI breakdown
popup (AED 4.3K). The mobile My Performance card uses the same expression.

Diamond (DJW), Precious (PRJW) and Uncut (UDJW) fall back to the raw
`profit` column because the studded categories don't carry meaningful
making / stone charge fields.

Returns (rows with negative `collected_making` / `stone_collected`) MUST flow
through the formula unchanged so they reduce GP. An earlier version of this
file floored those two inputs at 0; that silently hid every real return and
drifted Karama's Gold GP from 4,262 (Excel) to 5,315 (UI) on 11/05/2026.

v213.95 — IMPLAUSIBLE-GP GUARD: a single jewellery invoice can never have a
GP anywhere near its full sale value (real GP runs ~8-25%; a corrupt source
file once showed GP == turnover, i.e. ~100%). So if the primary formula yields
a GP greater than `GP_PLAUSIBLE_RATIO` (85%) of a positive net sale, we treat
that row as corrupt and:
  1. auto-correct from the ALTERNATE cost signal (raw `profit` for gold,
     making/stone margin for studded) when that value is itself plausible, else
  2. fall back to 0 (never inflate reports/incentives with a fake ~100% GP).
Legitimate rows (GP ≤ 85% of net) and returns (net ≤ 0) are untouched.
"""

# A single invoice's GP physically cannot exceed this fraction of its net sale.
GP_PLAUSIBLE_RATIO = 0.85

# pt.188 — RECLAIM (store-GP whitelist): barcodes whose genuine high margin is
# TRUSTED, so the implausible-GP guard below must NOT cap them. Referenced BY
# REFERENCE inside SAFE_GP_EXPR / GUARDED_RAW_GP_EXPR; `set_gp_whitelist()`
# mutates it in place so every importer picks up changes live (same trick as the
# tunable ceil). EMPTY list => `{"$in": [x, []]}` is always false => the guard is
# byte-identical to before (zero behaviour change). Salesman-incentive GP uses
# build_incentive_gp_expr() which intentionally does NOT consult this list.
_GP_WHITELIST = []

# pt.296 — Silver (SJW / SCSB) legitimately runs 80–95 % GP on net (cheap metal,
# making-driven price), so the implausible-GP guard must never rewrite it.
SILVER_GUARD_EXEMPT = ["SJW", "SCSB"]
_NOT_SILVER = {"$not": [{"$in": ["$article_type", SILVER_GUARD_EXEMPT]}]}
# pt.319 — a row accepted as genuine from the per-upload "Profit warnings" review
# (`gp_trusted: true`) keeps its full profit in store AND incentive GP.
_NOT_TRUSTED = {"$ne": [{"$ifNull": ["$gp_trusted", False]}, True]}

SAFE_GP_EXPR = {
    "$let": {
        "vars": {
            "gjwGp": {"$add": [
                {"$subtract": [
                    {"$ifNull": ["$collected_making", 0]},
                    {"$ifNull": ["$making_cost", 0]},
                ]},
                {"$subtract": [
                    {"$ifNull": ["$stone_collected", 0]},
                    {"$ifNull": ["$stone_cost", 0]},
                ]},
            ]},
            "rawGp": {"$ifNull": ["$profit", 0]},
            "isGold": {"$in": ["$article_type", ["GJW", "GCGB"]]},
            "netAmt": {"$ifNull": ["$net_amount", 0]},
        },
        "in": {
            "$let": {
                "vars": {
                    "primary": {"$cond": ["$$isGold", "$$gjwGp", "$$rawGp"]},
                    "alt": {"$cond": ["$$isGold", "$$rawGp", "$$gjwGp"]},
                    "ceil": {"$multiply": [GP_PLAUSIBLE_RATIO, "$$netAmt"]},
                },
                "in": {
                    "$cond": [
                        # Implausibly high GP on a real positive sale → corrupt row
                        # (UNLESS the barcode has been reclaimed / whitelisted).
                        {"$and": [
                            {"$gt": ["$$netAmt", 0]},
                            {"$gt": ["$$primary", "$$ceil"]},
                            {"$not": [{"$in": [{"$toUpper": {"$ifNull": ["$barcode", ""]}}, _GP_WHITELIST]}]},
                            _NOT_SILVER,
                            _NOT_TRUSTED,
                        ]},
                        {"$cond": [
                            # Alternate cost signal looks sane → auto-correct to it.
                            {"$and": [
                                {"$gte": ["$$alt", 0]},
                                {"$lte": ["$$alt", "$$ceil"]},
                            ]},
                            "$$alt",
                            0,  # no trustworthy value → don't inflate
                        ]},
                        "$$primary",
                    ]
                },
            }
        },
    }
}


# Same plausibility guard, but applied to the RAW stored `profit` column.
# `/v2/dashboard` reports the Excel "Profit" column directly (NOT the
# making-margin formula), and that matched the user's correct figures — so we
# must NOT switch its formula, only neutralise corrupt rows. Correct rows
# (profit ≤ 85% of net) pass through identically; a corrupt ~100%-GP row is
# recovered from the making/stone margin when that's sane, else set to 0.
GUARDED_RAW_GP_EXPR = {
    "$let": {
        "vars": {
            "primary": {"$ifNull": ["$profit", 0]},
            "altGp": {"$add": [
                {"$subtract": [
                    {"$ifNull": ["$collected_making", 0]},
                    {"$ifNull": ["$making_cost", 0]},
                ]},
                {"$subtract": [
                    {"$ifNull": ["$stone_collected", 0]},
                    {"$ifNull": ["$stone_cost", 0]},
                ]},
            ]},
            "netAmt": {"$ifNull": ["$net_amount", 0]},
        },
        "in": {
            "$let": {
                "vars": {"ceil": {"$multiply": [GP_PLAUSIBLE_RATIO, "$$netAmt"]}},
                "in": {
                    "$cond": [
                        {"$and": [
                            {"$gt": ["$$netAmt", 0]},
                            {"$gt": ["$$primary", "$$ceil"]},
                            {"$not": [{"$in": [{"$toUpper": {"$ifNull": ["$barcode", ""]}}, _GP_WHITELIST]}]},
                            _NOT_SILVER,
                            _NOT_TRUSTED,
                        ]},
                        {"$cond": [
                            {"$and": [
                                {"$gte": ["$$altGp", 0]},
                                {"$lte": ["$$altGp", "$$ceil"]},
                            ]},
                            "$$altGp",
                            0,
                        ]},
                        "$$primary",
                    ]
                },
            }
        },
    }
}



# ============================================================================
# Salesman-INCENTIVE GP (zero-making exempt barcodes) — v213.243
# ----------------------------------------------------------------------------
# For barcodes on the incentive-exempt list (below-cost / "zero making"
# promotional offers), the making_cost AND stone_cost are treated as 0 so the
# item no longer produces a NEGATIVE GP that unfairly drags down the salesman's
# incentive achievement. The true store GP (Sales Dashboard) uses SAFE_GP_EXPR /
# GUARDED_RAW_GP_EXPR and is unaffected. With an EMPTY exempt list the expression
# below is byte-identical to SAFE_GP_EXPR (zero behaviour change).
# ============================================================================


def _exempt_cost_expr(field: str, exempt_barcodes, zero_making_threshold_pct=None,
                      returned_barcodes=None):
    """Aggregation expr for a cost field (making_cost / stone_cost) forced to 0
    for incentive-EXEMPT items; otherwise the stored cost passes through.

    An item is exempt when EITHER:
      • its barcode is on the MANUAL exempt list, OR
      • (AUTO, v213.253) it is a GOLD piece (GJW/GCGB) whose MAKING discount is
        >= `zero_making_threshold_pct` (default 90%) — i.e. the making charge was
        effectively given away, so its below-cost loss must NOT drag down the
        salesman's incentive GP earned from other products. The TRUE store GP
        (Sales Dashboard, SAFE_GP_EXPR / GUARDED_RAW_GP_EXPR) is unaffected.

    RETURNS (2026-06 policy): if the barcode is in `returned_barcodes` (a piece
    that has a sales-RETURN line within the period being computed), the
    zero-making protection is REMOVED for BOTH its sale and return lines so the
    piece nets to its TRUE economic GP for the salesman's incentive — the seller
    no longer keeps unearned protection for a piece that was returned.

    Empty list + no/zero threshold -> exactly `{"$ifNull": ["$<field>", 0]}`
    (byte-identical to SAFE_GP_EXPR, no behaviour change)."""
    base = {"$ifNull": ["$" + field, 0]}
    cond = _exempt_cond(exempt_barcodes, zero_making_threshold_pct, returned_barcodes)
    if cond is None:
        return base
    return {"$cond": [cond, 0, base]}


def _exempt_cond(exempt_barcodes, zero_making_threshold_pct=None, returned_barcodes=None):
    """The per-row "incentive-exempt" boolean expression (see _exempt_cost_expr),
    or None when nothing is exempt."""
    conds = []
    bc = list(exempt_barcodes or [])
    if bc:
        conds.append({"$in": ["$barcode", bc]})
    if zero_making_threshold_pct and float(zero_making_threshold_pct) > 0:
        frac = float(zero_making_threshold_pct) / 100.0
        # gold piece whose making discount >= threshold, i.e.
        #   collected_making <= making_amount * (1 - frac)   [making_amount > 0]
        conds.append({"$and": [
            {"$in": ["$article_type", ["GJW", "GCGB"]]},
            {"$gt": [{"$ifNull": ["$making_amount", 0]}, 0]},
            {"$lte": [
                {"$ifNull": ["$collected_making", 0]},
                {"$multiply": [{"$ifNull": ["$making_amount", 0]}, (1.0 - frac)]},
            ]},
        ]})
    if not conds:
        return None
    cond = conds[0] if len(conds) == 1 else {"$or": conds}
    ret = list(returned_barcodes or [])
    if ret:
        # Protection applies ONLY when exempt AND the piece was NOT returned in
        # the period → a returned piece keeps its true (below-cost) making/stone.
        cond = {"$and": [cond, {"$not": [{"$in": ["$barcode", ret]}]}]}
    return cond


def build_incentive_gp_expr(exempt_barcodes=None, zero_making_threshold_pct=None,
                            returned_barcodes=None):
    """SAFE_GP_EXPR variant used ONLY for salesman-incentive GP. Making & stone
    cost are 0 for exempt items (manual barcode list OR gold pieces whose making
    discount >= `zero_making_threshold_pct`), EXCEPT for pieces in
    `returned_barcodes` (returned within the period) whose protection is removed
    so they net to true GP. Identical to SAFE_GP_EXPR when the list is empty AND
    no threshold is given."""
    # pt.303 — evaluate the (large $in-list) exempt test ONCE per row via a $let
    # var shared by both cost fields: ~2.5x faster on month/YTD roll-ups, identical result.
    cond = _exempt_cond(exempt_barcodes, zero_making_threshold_pct, returned_barcodes)
    if cond is None:
        mc = {"$ifNull": ["$making_cost", 0]}
        sc = {"$ifNull": ["$stone_cost", 0]}
    else:
        mc = {"$cond": ["$$isEx", 0, {"$ifNull": ["$making_cost", 0]}]}
        sc = {"$cond": ["$$isEx", 0, {"$ifNull": ["$stone_cost", 0]}]}
    expr = {
        "$let": {
            "vars": {
                "gjwGp": {"$add": [
                    {"$subtract": [{"$ifNull": ["$collected_making", 0]}, mc]},
                    {"$subtract": [{"$ifNull": ["$stone_collected", 0]}, sc]},
                ]},
                "rawGp": {"$ifNull": ["$profit", 0]},
                "isGold": {"$in": ["$article_type", ["GJW", "GCGB"]]},
                "netAmt": {"$ifNull": ["$net_amount", 0]},
            },
            "in": {
                "$let": {
                    "vars": {
                        "primary": {"$cond": ["$$isGold", "$$gjwGp", "$$rawGp"]},
                        "alt": {"$cond": ["$$isGold", "$$rawGp", "$$gjwGp"]},
                        "ceil": {"$multiply": [GP_PLAUSIBLE_RATIO, "$$netAmt"]},
                    },
                    "in": {
                        "$cond": [
                            {"$and": [
                                {"$gt": ["$$netAmt", 0]},
                                {"$gt": ["$$primary", "$$ceil"]},
                                _NOT_SILVER,
                                _NOT_TRUSTED,
                            ]},
                            {"$cond": [
                                {"$and": [
                                    {"$gte": ["$$alt", 0]},
                                    {"$lte": ["$$alt", "$$ceil"]},
                                ]},
                                "$$alt",
                                0,
                            ]},
                            "$$primary",
                        ]
                    },
                }
            },
        }
    }
    if cond is None:
        return expr
    return {"$let": {"vars": {"isEx": cond}, "in": expr}}



# ============================================================================
# pt.112 — LIVE-TUNABLE plausibility ratio (Admin → Settings → GP Thresholds)
# ----------------------------------------------------------------------------
# The two module-level expressions above bake GP_PLAUSIBLE_RATIO into a shared
# [ratio, "$$netAmt"] list. Every consumer imports these dicts BY REFERENCE, so
# mutating that list IN PLACE updates the guard everywhere at once — no per-call-
# site refactor across the ~80 usages. build_incentive_gp_expr() already reads
# the module global at call time, so it picks up the new value automatically.
# ============================================================================
_SAFE_CEIL = SAFE_GP_EXPR["$let"]["in"]["$let"]["vars"]["ceil"]["$multiply"]
_GUARDED_CEIL = GUARDED_RAW_GP_EXPR["$let"]["in"]["$let"]["vars"]["ceil"]["$multiply"]


def set_gp_plausible_ratio(ratio) -> bool:
    """Update the implausible-GP guard ratio live (0 < r <= 1). Returns True on
    success. Mutates the shared ceil lists in place (visible to all importers)
    and the module global (used by build_incentive_gp_expr)."""
    global GP_PLAUSIBLE_RATIO
    try:
        r = float(ratio)
    except (TypeError, ValueError):
        return False
    if not (0 < r <= 1):
        return False
    GP_PLAUSIBLE_RATIO = r
    _SAFE_CEIL[0] = r
    _GUARDED_CEIL[0] = r
    return True


def get_gp_plausible_ratio() -> float:
    return GP_PLAUSIBLE_RATIO


def set_gp_whitelist(barcodes) -> int:
    """Replace the store-GP RECLAIM whitelist: barcodes whose true profit is
    NEVER auto-capped in store GP (Sales Analysis, Sales Dashboard, PDF/Excel).
    Salesman-incentive GP (build_incentive_gp_expr) is unaffected. Mutates the
    shared list IN PLACE so all importers of SAFE_GP_EXPR / GUARDED_RAW_GP_EXPR
    see the change live. Returns the number of barcodes now whitelisted."""
    norm = []
    for b in (barcodes or []):
        s = str(b).strip().upper()
        if s and s not in norm:
            norm.append(s)
    _GP_WHITELIST[:] = norm
    return len(_GP_WHITELIST)


def get_gp_whitelist() -> list:
    return list(_GP_WHITELIST)
