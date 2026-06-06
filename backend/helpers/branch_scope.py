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
    "HEAD OFFICE": "HO",
    "HO": "HO",
}


def normalize_branch(name: Optional[str]) -> str:
    """Fold any branch name variant to its canonical UPPER-CASE form.

    Examples:
      "AL Karama"   -> "KARAMA"
      "mussafah"    -> "MUSAFFAH"
      "MUSAFFAH"    -> "MUSAFFAH"
      "Al Barsha"   -> "BARSHA"
    """
    if not name:
        return ""
    # First strip any leading "AL " / "AL-" and uppercase, then look up in alias.
    s = re.sub(r"^al[\s-]+", "", str(name).strip(), flags=re.IGNORECASE)
    upper = s.upper().strip()
    # Try direct match first, then with "AL " re-added (some keys have AL prefix).
    if upper in _BRANCH_ALIAS_MAP:
        return _BRANCH_ALIAS_MAP[upper]
    full_upper = str(name).strip().upper()
    if full_upper in _BRANCH_ALIAS_MAP:
        return _BRANCH_ALIAS_MAP[full_upper]
    return upper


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
    alts = "|".join(sorted(re.escape(v) for v in variants if v))
    if not alts:
        alts = re.escape(canon)
    return {"$regex": f"^({alts})$", "$options": "i"}


async def get_user_allowed_branches(db, employee_id: Optional[str]) -> Optional[List[str]]:
    """Return list of normalized branches the user can access.

    Returns:
        None — no scoping (global view, e.g. superadmin)
        [] — user has no assigned branches (block all)
        ["KARAMA", ...] — only these branches allowed
    """
    if not employee_id:
        return None  # No employee_id → assume global (legacy behavior)

    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "role": 1, "assigned_branches": 1, "branch": 1, "branches": 1, "can_view_all_branches": 1},
    )
    if not user:
        return None

    role = (user.get("role") or "").lower()
    if role in GLOBAL_VIEW_ROLES or user.get("can_view_all_branches") is True:
        return None

    raw = (
        user.get("assigned_branches")
        or user.get("branches")
        or ([user.get("branch")] if user.get("branch") else [])
    )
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

