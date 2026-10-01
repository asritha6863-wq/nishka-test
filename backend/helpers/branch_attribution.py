"""Employee-Management branch attribution (v213.168).

Single source of truth: a salesperson's branch is their CURRENT Employee-Management
branch (`users.branch_id`). When staff transfer (e.g. HAMDAN -> BARSHA) their sales/GP
must re-attribute to the new branch everywhere, instantly, without touching the raw
`sales_invoices` (whose `branch` is the till where the bill was physically rung).

This module computes the override DYNAMICALLY at query time (the preview runs read-only,
and we want branch changes to reflect immediately), via:
  * `build_branch_override_map(db)` -> {SALES_NAME_UPPER: BRANCH}
  * `branch_attr_stages(name_to_branch)` -> MongoDB pipeline stages that rewrite each
    document's `branch` to the salesperson's home branch (insert right after the date
    `$match`, BEFORE any branch grouping/filter).

Resigned employees are KEPT in the map under their LAST branch (user decision 'a'):
they were staff when they sold, so their in-month sales still count under that store.
Aliases (Salesperson Linking) follow the linked employee's branch; any sales name not
linked to an employee falls back to the bill's own branch.
"""
from typing import Dict, List
import time

# ── Short-TTL cache for slowly-changing attribution config (v213.182) ──
# build_branch_override_map / build_excluded_seller_names scan the whole users
# collection and are called several times per request across many dashboard,
# report and target endpoints. The data they return (home-branch mapping,
# sales-eligibility) changes only when HR edits staff — NOT per sale — so a
# 60s in-process cache cuts ~1s+ off every dashboard load without affecting any
# GP/sales figure (those are always computed fresh from sales_invoices).
_ATTR_CACHE_TTL = 60.0  # seconds
_attr_cache: Dict[str, tuple] = {}  # key -> (expires_at_monotonic, value)


def _attr_cache_get(key: str):
    hit = _attr_cache.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    return None


def _attr_cache_put(key: str, value):
    _attr_cache[key] = (time.monotonic() + _ATTR_CACHE_TTL, value)


def clear_attribution_cache():
    """Drop cached branch/eligibility config so the next read recomputes
    immediately. Call after HR edits a staff branch / eligibility."""
    _attr_cache.clear()


async def build_branch_override_map(db) -> Dict[str, str]:
    """SALES_NAME_UPPER -> home (Employee-Management) branch.

    Includes every employee (active AND resigned -> last branch) plus every
    Salesperson-Linking alias resolved to its employee's CURRENT branch.
    """
    cached = _attr_cache_get("branch_override_map")
    if cached is not None:
        return cached
    by_id: Dict[str, str] = {}      # employee_id -> branch
    name_map: Dict[str, str] = {}   # NAME_UPPER -> branch
    async for u in db["users"].find(
        {}, {"_id": 0, "name": 1, "branch_id": 1, "branch": 1, "employee_id": 1}
    ):
        br = (u.get("branch_id") or u.get("branch") or "").strip().upper()
        if not br:
            continue
        eid = str(u.get("employee_id") or "").strip()
        if eid:
            by_id[eid] = br
        nm = (u.get("name") or "").strip().upper()
        if nm:
            name_map[nm] = br

    # Aliases -> the linked employee's CURRENT branch (fallback to the alias' own
    # stored branch_id if the employee record is missing).
    async for a in db["salesperson_aliases"].find(
        {}, {"_id": 0, "sales_name": 1, "employee_id": 1, "branch_id": 1}
    ):
        sn = (a.get("sales_name") or "").strip().upper()
        if not sn:
            continue
        br = by_id.get(str(a.get("employee_id") or "").strip()) or (a.get("branch_id") or "").strip().upper()
        if br:
            name_map[sn] = br
    _attr_cache_put("branch_override_map", name_map)
    return name_map


def _norm_ws(s: str) -> str:
    """Uppercase + collapse internal whitespace (so 'SANNA  HUSSAIN' == 'SANNA HUSSAIN')."""
    return " ".join((s or "").upper().split())


async def build_alias_name_map(db) -> Dict[str, str]:
    """POS `sales_person` spelling (whitespace-normalised UPPER) -> the linked
    employee's CURRENT name (UPPER), from the Salesperson-Linking
    `salesperson_aliases` collection.

    Used to MERGE a linked sales spelling (e.g. 'ABIN' / 'SANNA  HUSSAIN') into the
    employee's roster row ('ABIN KANAPATTIL PRABHAKARAN' / 'SANNA') so the
    performance grid shows ONE person instead of a duplicate sales row + roster row.
    Resolves the canonical name via `employee_id` -> `users.name` so it stays
    correct even if the employee was renamed after the link was created.
    """
    emp_name: Dict[str, str] = {}
    async for u in db["users"].find({}, {"_id": 0, "employee_id": 1, "name": 1}):
        eid = str(u.get("employee_id") or "").strip()
        nm = (u.get("name") or "").strip().upper()
        if eid and nm:
            emp_name[eid] = nm

    out: Dict[str, str] = {}
    async for a in db["salesperson_aliases"].find(
        {}, {"_id": 0, "sales_name_norm": 1, "sales_name": 1, "employee_id": 1, "employee_name": 1}
    ):
        src = _norm_ws(a.get("sales_name_norm") or a.get("sales_name") or "")
        canon = emp_name.get(str(a.get("employee_id") or "").strip()) or (a.get("employee_name") or "").strip().upper()
        if src and canon:
            out[src] = canon
    return out



def branch_attr_stages(
    name_to_branch: Dict[str, str],
    name_field: str = "sales_person",
    branch_field: str = "branch",
    exclude_upper: List[str] = None,
) -> List[dict]:
    """Pipeline stages that rewrite `branch_field` to the salesperson's home branch.

    Insert immediately AFTER the initial date `$match` and BEFORE any branch grouping
    or branch filter, so all downstream `$branch` references use the home branch.
    A salesperson not present in the map keeps the bill's original branch.

    `exclude_upper` (optional): UPPERCASE salesperson names whose bills are dropped
    (directors / HO / non-sales staff) so store rollups match the Performance grid.

    v213.176 (13/06/2026 — user-approved REVERSAL of v213.168): the home-branch
    REWRITE is DISABLED. Sales/GP now attribute to the SALE-LOCATION branch (the
    till where the bill was physically rung) so EVERY dashboard reconciles with the
    Sales Turnover module (which groups by the raw invoice `branch`). The
    `name_to_branch` argument is kept for signature stability but is no longer used
    to rewrite `branch_field`. Only the optional `exclude_upper` drop-filter remains.
    """
    stages: List[dict] = []
    if exclude_upper:
        stages.append({"$match": {"$expr": {"$not": {"$in": [
            {"$toUpper": {"$trim": {"input": {"$ifNull": ["$" + name_field, ""]}}}},
            list(exclude_upper),
        ]}}}})
    return stages


async def home_branch_stages_from_match(
    db, match_filter: dict, exclude_directors: bool = False, name_field: str = "sales_person"
) -> List[dict]:
    """Pop any `branch` filter out of `match_filter` (mutates it) and return the
    pipeline stages that rewrite `$branch` -> the salesperson's HOME branch, then
    re-apply that branch filter on the REWRITTEN value.

    Usage:
        _home = await home_branch_stages_from_match(db, match_filter)
        pipeline = [{"$match": match_filter}, *_home, {"$group": ...}]

    `exclude_directors=True` additionally drops director/HO personal bills (used by
    store rollups that must reconcile with the salesperson grid). Stock-analysis
    views keep it False so totals are preserved — only re-attribution happens.
    """
    branch_val = match_filter.pop("branch", None)
    override = await build_branch_override_map(db)
    excluded = await build_excluded_seller_names(db) if exclude_directors else None
    stages = branch_attr_stages(override, name_field=name_field, exclude_upper=excluded)
    if branch_val is not None:
        stages.append({"$match": {"branch": branch_val}})
    return stages


async def build_excluded_seller_names(db) -> List[str]:
    """UPPERCASE names of users who are NOT sales-target-eligible (directors / HO /
    non-sales / inactive). Their personal bills are excluded from salesperson-level
    store rollups so the store cards reconcile with the Performance grid."""
    from routes.sales_dashboard.core import _is_sales_target_eligible  # lazy: avoid cycle
    cached = _attr_cache_get("excluded_seller_names")
    if cached is not None:
        return cached
    out: List[str] = []
    async for u in db["users"].find(
        {}, {"_id": 0, "name": 1, "branch_id": 1, "branch": 1, "designation": 1, "department": 1, "section": 1,
             "role": 1, "is_active": 1, "is_sales_eligible": 1, "always_include_in_targets": 1, "exclude_from_targets": 1}
    ):
        if not _is_sales_target_eligible(u):
            nm = (u.get("name") or "").strip().upper()
            if nm:
                out.append(nm)
    _attr_cache_put("excluded_seller_names", out)
    return out
