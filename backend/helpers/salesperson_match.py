"""Resolve salesperson names (as they appear in uploaded sales data) to the
matching employee record, so the UI/reports can show a compact employee code
(e.g. "124 — SHIBIN MOYIN") instead of long, mismatched names.

Resolution order (most reliable first):
  1. Manual alias    — admin-curated `salesperson_aliases` mapping.
  2. Exact match     — sales name == employee name (whitespace-normalized).
  3. Safe auto-match — sales name tokens (>=2) are a unique subset of exactly
                       one employee's name tokens AND share the same first
                       token. Conservative on purpose: never guesses on a
                       single token or an ambiguous match, so it can't attach
                       the wrong person's code.

Returns {original_sales_name: {"code": employee_id, "name": employee_name,
"branch_id": branch_id}} for every name it could confidently resolve.
"""
import re
import time
from typing import Dict, Iterable

ALIAS_COL = "salesperson_aliases"

# ── Short-TTL cache for the employee/alias match index (v213.182) ──
# resolve_salesperson_codes() rescans the whole users + aliases collections on
# every call to build its lookup index, even though that index changes only
# when HR edits staff or admin edits aliases — NOT per sale. Dashboards call
# this once per request (sometimes more). Cache the prebuilt index for 60s so
# the rescans don't repeat. The per-name matching still runs fresh each call.
_MATCH_IDX_TTL = 60.0
_match_idx_cache: dict = {}  # key -> (expires_at_monotonic, value)


async def _load_match_index(db):
    hit = _match_idx_cache.get("idx")
    if hit and hit[0] > time.monotonic():
        return hit[1]
    employees = []
    async for u in db["users"].find(
        {"name": {"$ne": None}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1},
    ):
        eid = u.get("employee_id")
        nm = u.get("name")
        if not eid or not nm:
            continue
        n = normalize_person_name(nm)
        employees.append((eid, nm, n, frozenset(n.split()), u.get("branch_id")))

    exact_map: Dict[str, tuple] = {}
    for eid, raw, n, toks, br in employees:
        exact_map.setdefault(n, (eid, raw, br))  # first record wins on dup names

    alias_to_eid: Dict[str, str] = {}
    async for a in db[ALIAS_COL].find({}, {"_id": 0, "sales_name": 1, "employee_id": 1}):
        sn = a.get("sales_name")
        eid = a.get("employee_id")
        if sn and eid:
            alias_to_eid[normalize_person_name(sn)] = eid
    eid_to_emp = {eid: (eid, raw, br) for eid, raw, n, toks, br in employees}

    idx = (employees, exact_map, alias_to_eid, eid_to_emp)
    _match_idx_cache["idx"] = (time.monotonic() + _MATCH_IDX_TTL, idx)
    return idx


def clear_salesperson_match_cache():
    """Drop the cached match index so the next resolve recomputes immediately.
    Call after HR edits staff names / admin edits salesperson aliases."""
    _match_idx_cache.clear()



def normalize_person_name(s) -> str:
    """Uppercase + collapse internal whitespace. Mirrors how sales names and
    employee names are compared everywhere else."""
    return re.sub(r"\s+", " ", str(s or "").strip()).upper()


async def resolve_salesperson_codes(db, sales_names: Iterable[str]) -> Dict[str, dict]:
    names = [s for s in sales_names if s and str(s).strip()]
    if not names:
        return {}

    # Load the prebuilt employee/alias match index (cached 60s — see above).
    employees, exact_map, alias_to_eid, eid_to_emp = await _load_match_index(db)

    result: Dict[str, dict] = {}
    for sp in names:
        key = normalize_person_name(sp)
        hit = None
        # 1. manual alias
        if key in alias_to_eid and alias_to_eid[key] in eid_to_emp:
            hit = eid_to_emp[alias_to_eid[key]]
        # 2. exact name
        elif key in exact_map:
            hit = exact_map[key]
        else:
            # 3. safe unique token-subset auto-match
            sp_toks = set(key.split())
            if len(sp_toks) >= 2:
                first = key.split()[0]
                cands = {
                    eid
                    for eid, raw, n, toks, br in employees
                    if sp_toks.issubset(toks) and n.split()[:1] == [first]
                }
                if len(cands) == 1:
                    hit = eid_to_emp[next(iter(cands))]
        if hit:
            result[sp] = {"code": hit[0], "name": hit[1], "branch_id": hit[2]}
    return result
