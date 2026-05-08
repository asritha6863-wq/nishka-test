"""Single source of truth for the Gold GP MongoDB aggregation expression.

Keeping this in one place prevents drift the next time GP semantics change.
Both `routes/sales_dashboard.py` and `routes/reports.py` import from here.

User's GP formula (gold):
    GP = (Collected Making Amount − Making Cost) + (Stone Charge − Stone Cost)

Diamond / studded fall back to the raw `profit` column.

`$max:[…, 0]` floors `collected_making` and `stone_collected` at 0 so a small
number of historical rows where the post-discount migration over-subtracted
(because they were already net-discount at import time) don't drag totals
negative. Genuinely negative line items (returns) hit through `making_cost`
and `stone_cost`, which can still go below zero.
"""

SAFE_GP_EXPR = {
    "$cond": [
        {"$in": ["$article_type", ["GJW", "GCGB"]]},
        {"$add": [
            {"$subtract": [
                {"$max": [{"$ifNull": ["$collected_making", 0]}, 0]},
                {"$ifNull": ["$making_cost", 0]},
            ]},
            {"$subtract": [
                {"$max": [{"$ifNull": ["$stone_collected", 0]}, 0]},
                {"$ifNull": ["$stone_cost", 0]},
            ]},
        ]},
        {"$ifNull": ["$profit", 0]},
    ]
}
