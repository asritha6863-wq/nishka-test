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
                        # Implausibly high GP on a real positive sale → corrupt row.
                        {"$and": [
                            {"$gt": ["$$netAmt", 0]},
                            {"$gt": ["$$primary", "$$ceil"]},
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


def _exempt_cost_expr(field: str, exempt_barcodes):
    """Aggregation expr for a cost field (making_cost / stone_cost) forced to 0
    for incentive-EXEMPT barcodes; otherwise the stored cost passes through.
    Empty list -> exactly `{"$ifNull": ["$<field>", 0]}` (no behaviour change)."""
    base = {"$ifNull": ["$" + field, 0]}
    bc = list(exempt_barcodes or [])
    if not bc:
        return base
    return {"$cond": [{"$in": ["$barcode", bc]}, 0, base]}


def build_incentive_gp_expr(exempt_barcodes=None):
    """SAFE_GP_EXPR variant used ONLY for salesman-incentive GP. Making & stone
    cost are 0 for exempt barcodes. Identical to SAFE_GP_EXPR when the list is
    empty."""
    mc = _exempt_cost_expr("making_cost", exempt_barcodes)
    sc = _exempt_cost_expr("stone_cost", exempt_barcodes)
    return {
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
