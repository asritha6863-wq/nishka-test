"""Centralized branch-scoping for role-based access.

A director / manager / cluster_director can see only branches assigned to
them. SuperAdmin / COO / MD / Chairman bypass scoping (see all branches).

Usage:
    allowed = await get_user_allowed_branches(employee_id)
    # allowed is None → no scoping (full access)
    # allowed is [] → user has no branch access (block)
    # allowed is ["KARAMA","BARSHA"] → filter results to these branches
"""
from __future__ import annotations
from typing import Optional, List, Set
import re


# Roles that bypass branch scoping entirely.
# v213.50 — HR added. HR is a head-office function — they review and report
# on ALL employees across every branch, not their own branch only. Without
# this, an HR user with `branch="HO"` (head-office) sees zero salespeople
# on `/director/performance-review` because no salesperson is assigned to
# the HO branch.
GLOBAL_VIEW_ROLES = {"superadmin", "coo", "chairman", "md", "ceo", "hr"}


# Alias map — fold every known spelling variant into a single canonical
# branch name. Mirrors `BRANCH_CANONICAL_MAP` in routes/sales_dashboard.py
# so that director-scope filtering and dashboard aggregation use the same
# rules. Without this, a director whose `assigned_branches` was typed as
# "MUSSAFAH" (double-S) gets filtered against invoices tagged "MUSAFFAH"
# (double-F) — the heatmap would silently hide their busiest branch.
_BRANCH_ALIAS_MAP = {
    "BARSHA": "BARSHA",
    "AL BARSHA": "BARSHA",
    "KARAMA": "KARAMA",
    "AL KARAMA": "KARAMA",
    "MUSAFFAH": "MUSAFFAH",
    "MUSSAFAH": "MUSAFFAH",
    "MUSSAFFAH": "MUSAFFAH",
    "MUSAFAH": "MUSAFFAH",
    "AL MUSAFFAH": "MUSAFFAH",
    "AL MUSSAFAH": "MUSAFFAH",
    "AL MUSSAFFAH": "MUSAFFAH",
    "HAMDAN": "HAMDAN",
    "AL HAMDAN": "HAMDAN",
    "SAFARI MALL": "SAFARI MALL",
    "SAFARI MALL-SHARJAH": "SAFARI MALL",
    "SAFARI MALL SHARJAH": "SAFARI MALL",
    "SAFARI": "SAFARI MALL",
    "HEAD OFFICE": "HO",
    "HEADOFFICE": "HO",
    "HO": "HO",
}


def _dyn_maps() -> dict:
    """pt.445 — the Branch-Management driven alias maps (routes/sales_dashboard/core.py), read lazily to avoid an import cycle."""
    try:
        from routes.sales_dashboard.core import _DYN_BRANCH_ALIASES
        return _DYN_BRANCH_ALIASES
    except Exception:  # noqa: BLE001
        return {}


def _core_map() -> dict:
    """pt.486 — the Sales-dashboard hard-coded spellings (e.g. 'SILVER - MUSAFFAH' → 'SILVER-MUSSAFAH') so scoping, the
    store picker and the invoice aggregations fold the same spellings to the same store."""
    try:
        from routes.sales_dashboard.core import BRANCH_CANONICAL_MAP
        return BRANCH_CANONICAL_MAP
    except Exception:  # noqa: BLE001
        return {}


def normalize_branch(name: Optional[str]) -> str:
    """Fold any branch name variant to its canonical UPPER-CASE form.

    Examples:
      "AL Karama"   -> "KARAMA"
      "mussafah"    -> "MUSAFFAH"
      "MUSAFFAH"    -> "MUSAFFAH"
      "Al Barsha"   -> "BARSHA"
      "Al quoz" / "QUOZ" -> "AL QUOZ"  (pt.445 — a store added in Branch Management, with its aliases, wins over the
                                        generic "strip AL" rule, so one new branch is the same branch everywhere)
      "SILVER - MUSAFFAH" -> "SILVER-MUSSAFAH"  (pt.486 — the JewelStep export spelling folds to the branch master)
    """
    if not name:
        return ""
    full_upper = str(name).strip().upper()
    if full_upper in _BRANCH_ALIAS_MAP:
        return _BRANCH_ALIAS_MAP[full_upper]
    core = _core_map()
    if full_upper in core:
        return core[full_upper]
    dyn = _dyn_maps()
    learned = dyn.get("learned") or {}
    if full_upper in learned:
        return learned[full_upper]
    ak = "".join(ch for ch in full_upper if ch.isalnum())
    alnum = dyn.get("alnum") or {}
    if ak and ak in alnum:
        return alnum[ak]
    # First strip any leading "AL " / "AL-" and uppercase, then look up in alias.
    s = re.sub(r"^al[\s-]+", "", str(name).strip(), flags=re.IGNORECASE)
    upper = s.upper().strip()
    if upper in _BRANCH_ALIAS_MAP:
        return _BRANCH_ALIAS_MAP[upper]
    return upper


def branch_spellings(name: Optional[str]) -> List[str]:
    """pt.445 — every spelling known for a branch (static map + Branch-Management aliases + the name itself)."""
    canon = normalize_branch(name)
    out = {canon}
    out |= {k for k, v in _BRANCH_ALIAS_MAP.items() if v == canon}
    out |= {k for k, v in _core_map().items() if v == canon}
    out |= {k for k, v in (_dyn_maps().get("learned") or {}).items() if v == canon}
    return sorted(x for x in out if x)


def branch_match_regex(name: Optional[str]) -> dict:
    """A Mongo case-insensitive regex matching EVERY known spelling of a
    branch's canonical form. Use for queries against collections whose `branch`
    field may hold mixed spellings (walk-ins, targets, invoices), e.g.::

        db.x.find({"branch": branch_match_regex("KARAMA")})

    matches 'KARAMA', 'Al Karama', 'AL KARAMA', etc. — so a store-name
    capitalization/spelling mismatch can never hide rows again.
    """
    canon = normalize_branch(name)
    variants = {k for k, v in _BRANCH_ALIAS_MAP.items() if v == canon}
    variants.add(canon)
    variants |= set(branch_spellings(canon))  # pt.445 — Branch-Management aliases too
    alts = "|".join(sorted(re.escape(v) for v in variants if v))
    if not alts:
        alts = re.escape(canon)
    return {"$regex": f"^({alts})$", "$options": "i"}


async def get_director_branch_codes(db, employee_id: Optional[str]) -> List[str]:
    """Normalized branch codes this user is the DIRECTOR of.

    Source of truth: db.branches.director_id (which mirrors db.masters since
    v213.142). This is how a director/cluster/zonal director's scope is derived
    — NOT their stale stationed `branch_id`. e.g. employee 012 (stationed
    branch_id=BARSHA) directs KARAMA, so this returns ["KARAMA"].
    """
    if not employee_id:
        return []
    out: List[str] = []
    # Skip INACTIVE branches — a stale directorship of a closed branch (e.g. an
    # inactive MEENA BAZAR) must never trap a director's scope to a dead branch
    # with zero data (which made their dashboards show nothing).
    async for b in db.branches.find(
        {"director_id": employee_id, "status": {"$ne": "inactive"}},
        {"_id": 0, "branch_id": 1},
    ):
        bid = b.get("branch_id")
        if bid:
            out.append(normalize_branch(bid))
    return list(dict.fromkeys(out))


async def get_user_allowed_branches(db, employee_id: Optional[str]) -> Optional[List[str]]:
    """Return list of normalized branches the user can access.

    Rule (v213.143): a director/cluster/zonal director sees the branches they
    DIRECT (db.branches.director_id) COMBINED with any explicit
    `assigned_branches`. Their stationed `branch` is only a last-resort fallback
    (managers/employees with no other scope) — never used to widen a director's
    scope (that caused "Shinoj directs KARAMA but saw BARSHA").

    Returns:
        None — no scoping (global view, e.g. superadmin / coo / hr)
        [] — role-restricted with no branch access (block all)
        ["KARAMA", ...] — only these branches allowed
    """
    if not employee_id:
        return None  # No employee_id → assume global (legacy behavior)

    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "role": 1, "assigned_branches": 1, "branch": 1, "branch_id": 1, "branches": 1, "can_view_all_branches": 1},
    )
    if not user:
        return None

    role = (user.get("role") or "").lower()
    if role in GLOBAL_VIEW_ROLES or user.get("can_view_all_branches") is True:
        return None

    raw: List[str] = []
    raw += list(user.get("assigned_branches") or [])
    raw += list(user.get("branches") or [])
    raw += await get_director_branch_codes(db, employee_id)

    # Stationed-branch fallback ONLY when nothing else applies (managers/employees).
    # Users store their station in `branch_id` (mixed-case); the legacy `branch`
    # field is almost always empty — reading only `branch` silently gave every
    # manager (and any director without assigned_branches) an EMPTY scope, so
    # they saw zero salespeople. Fall back to branch_id too.
    if not raw:
        station = user.get("branch") or user.get("branch_id")
        if station:
            raw = [station]

    if not raw:
        return []  # Role-restricted but nothing assigned — block

    return list({normalize_branch(b) for b in raw if b})


async def get_directee_names(db, director_id: str) -> Set[str]:
    """Return UPPER-CASED names of all employees whose `director_id` matches.

    Used for Option-A salesperson scoping: each salesperson is owned by exactly
    one primary director (set in Employee Management → Reporting Hierarchy →
    Director dropdown). Only that director can edit their target.
    """
    if not director_id:
        return set()
    names: Set[str] = set()
    async for u in db.users.find(
        {"director_id": director_id},
        {"_id": 0, "name": 1},
    ):
        nm = (u.get("name") or "").upper().strip()
        if nm:
            names.add(nm)
    return names

