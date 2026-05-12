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
"""

SAFE_GP_EXPR = {
    "$cond": [
        {"$in": ["$article_type", ["GJW", "GCGB"]]},
        {"$add": [
            {"$subtract": [
                {"$ifNull": ["$collected_making", 0]},
                {"$ifNull": ["$making_cost", 0]},
            ]},
            {"$subtract": [
                {"$ifNull": ["$stone_collected", 0]},
                {"$ifNull": ["$stone_cost", 0]},
            ]},
        ]},
        {"$ifNull": ["$profit", 0]},
    ]
}
