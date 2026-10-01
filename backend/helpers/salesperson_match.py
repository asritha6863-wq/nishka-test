"""Resolve salesperson names (as they appear in uploaded sales data) to the
matching employee record, so the UI/reports can show a compact employee code
(e.g. "124 — SHIBIN MOYIN") instead of long, mismatched names.

Resolution order (most reliable first):
  1. Manual alias    — admin-curated `salesperson_aliases` mapping.
  2. Exact match     — sales name == employee name (whitespace-normalized).
  3. Safe auto-match — sales name tokens (>=2) are a unique subset of exactly
                       one employee's name tokens AND share the same first
                       token. Conservative on purpose: never guesses on an
                       ambiguous match, so it can't attach the wrong person.
  4. First-name only — pt.299: a SINGLE-token POS name (e.g. 'VASIL', 'SANNA')
                       that is the first name of exactly ONE active employee.
                       Ambiguous first names (two AJNAS's) are NOT resolved
                       here — the upload-time auto-linker disambiguates those
                       by the branch the bills were rung at and persists an
                       alias, which rule 1 then honours.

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
    first_tok_active: Dict[str, list] = {}  # pt.299 — first name -> [eid] (ACTIVE staff only)
    async for u in db["users"].find(
        {"name": {"$ne": None}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "is_active": 1},
    ):
        eid = u.get("employee_id")
        nm = u.get("name")
        if not eid or not nm:
            continue
        n = normalize_person_name(nm)
        employees.append((eid, nm, n, frozenset(n.split()), u.get("branch_id")))
        if u.get("is_active") is not False and n.split():
            first_tok_active.setdefault(n.split()[0], []).append(eid)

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

    idx = (employees, exact_map, alias_to_eid, eid_to_emp, first_tok_active)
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
    employees, exact_map, alias_to_eid, eid_to_emp, first_tok_active = await _load_match_index(db)

    result: Dict[str, dict] = {}
    for sp in names:
        key = normalize_person_name(sp)
        hit = None
        rule = None
        # 1. manual alias
        if key in alias_to_eid and alias_to_eid[key] in eid_to_emp:
            hit = eid_to_emp[alias_to_eid[key]]
            rule = "alias"
        # 2. exact name
        elif key in exact_map:
            hit = exact_map[key]
            rule = "exact"
        else:
            sp_toks = set(key.split())
            if len(sp_toks) >= 2:
                # 3. safe unique token-subset auto-match
                first = key.split()[0]
                cands = {
                    eid
                    for eid, raw, n, toks, br in employees
                    if sp_toks.issubset(toks) and n.split()[:1] == [first]
                }
                if len(cands) == 1:
                    hit = eid_to_emp[next(iter(cands))]
                    rule = "token_subset"
            elif len(sp_toks) == 1:
                # 4. pt.299 — first-name-only POS spelling, unique among ACTIVE staff
                cands = first_tok_active.get(key, [])
                if len(cands) == 1 and cands[0] in eid_to_emp:
                    hit = eid_to_emp[cands[0]]
                    rule = "first_name"
        if hit:
            result[sp] = {"code": hit[0], "name": hit[1], "branch_id": hit[2], "rule": rule}
    return result



async def target_canon_keys(db, target_rows) -> list:
    """Canonical UPPER-name key for every target row (aligned with `target_rows`).

    pt.299 — IDENTITY BY employee_id. Every target row saved since v213.152
    carries the person's stable `employee_id`; key the row by that employee's
    CURRENT HR name so an HR rename (SANNA -> SANNA HUSSAIN) or a target stored
    under a POS spelling (AJNAS / VASIL) can never detach the target again.
    Falls back to name resolution only for legacy rows without an id."""
    names = list({(t.get("employee_name") or "").strip()
                  for t in target_rows if (t.get("employee_name") or "").strip()})
    codes = await resolve_salesperson_codes(db, names)
    _, _, _, eid_to_emp, _ = await _load_match_index(db)

    def _canon_key(t):
        eid = str(t.get("employee_id") or "").strip()
        if eid and eid in eid_to_emp:
            return normalize_person_name(eid_to_emp[eid][1])
        nm = (t.get("employee_name") or "").strip()
        info = codes.get(nm)
        if info and info.get("name"):
            return info["name"].strip().upper()
        return nm.upper()

    return [_canon_key(t) for t in target_rows]


async def build_target_maps(db, target_rows):
    """Build (sales_target, gp_target) dicts keyed by the employee's CANONICAL
    name — resolved via manual alias → exact → safe token-subset (the same
    resolver the sales aggregation uses) — deduped to the most-recently-updated
    row per employee.

    Single source of truth for attaching monthly targets to salespeople so that
    Set-Targets, Performance Review, the Payout Sheet and the Incentive Audit all
    agree even when a target is stored under a POS spelling (e.g. a target saved
    as 'NITHYALAKSHMI M' attaches to 'NITHYALAKSHMI MUPPIDATHI'). Callers whose
    roster keys are canonical employee names (i.e. anything using
    aggregate_salespeople_performance) look targets up directly by that key.
    """
    keys = await target_canon_keys(db, target_rows)

    def _ua(t):
        return str(t.get("updated_at") or "").replace(" ", "T")[:26]

    best = {}
    for t, k in zip(target_rows, keys):
        raw = (t.get("employee_name") or "").strip()
        if not raw and not t.get("employee_id"):
            continue
        if k not in best or _ua(t) >= _ua(best[k]):
            best[k] = t

    sales_t, gp_t = {}, {}
    for k, t in best.items():
        st = float(t.get("target_amount") or 0)
        gt = float(t.get("gp_target_amount") or 0)
        if st:
            sales_t[k] = st
        if gt:
            gp_t[k] = gt
    return sales_t, gp_t, best
