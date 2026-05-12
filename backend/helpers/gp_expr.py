"""Single source of truth for the Gold GP MongoDB aggregation expression.

Keeping this in one place prevents drift the next time GP semantics change.
Both `routes/sales_dashboard.py` and `routes/reports.py` import from here.

User's GP formula (gold):
    GP = (Collected Making Amount − Making Cost) + (Stone Charge − Stone Cost)

Diamond / studded fall back to the raw `profit` column.

Returns (rows with negative `collected_making` / `stone_collected`) MUST flow
through the formula unchanged so they reduce GP — the Excel source-of-truth
and the KPI breakdown popup both do this. An earlier version of this file
floored those two inputs at 0 to defend against a small handful of
historically-migrated rows, but that silently hid every real return and
drifted Karama's Gold GP from 4,262 (Excel) to 5,315 (UI) on 11/05/2026.
The data-quality concern for the legacy rows is addressed at import time
(see `routes/reports.py::_normalize_legacy_row`) rather than by hiding
returns here.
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
