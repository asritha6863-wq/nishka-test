"""Cascade: remove a deactivated employee's CURRENT & FUTURE GP targets.

When an employee is marked resigned/inactive — via the single "Disable" action,
a bulk resigned-list import, or active-list reconciliation — their forward-looking
GP targets must be removed so they stop appearing in Target vs Actual and the
target-setting screens.

PAST months are intentionally preserved so historical reports and incentive runs
stay intact (per product decision). "Current" is anchored to UAE local time.
"""
from helpers.uae_date import uae_now

EMP_TARGETS_COL = "employee_sales_targets"


async def remove_current_future_targets(db, employee_id: str) -> int:
    """Delete current-month + future GP target rows for an employee.

    Returns the number of target rows deleted. Safe to call for any employee
    (returns 0 when there's nothing to remove, e.g. a brand-new hire).
    """
    eid = (employee_id or "").strip()
    if not eid:
        return 0
    now = uae_now()
    cur_year, cur_month = now.year, now.month
    query = {
        "employee_id": eid,
        "$or": [
            {"year": {"$gt": cur_year}},
            {"year": cur_year, "month": {"$gte": cur_month}},
        ],
    }
    res = await db[EMP_TARGETS_COL].delete_many(query)
    return res.deleted_count
