"""
Incentive Pool Distribution (v213.237, 27/06/2026).

Each eligible salesperson's GROSS incentive splits 3 ways (all configurable):
  • split_direct_pct      -> paid directly to the salesperson (their app)
  • split_store_pool_pct  -> that store's support pool (Managers / Senior Sales
                             Managers / Cashiers / Guest Relations) — store-wise
  • split_ho_pool_pct     -> company-wide Head-Office pool

This module stores ONLY the configuration (the split %s live on the active
incentive setting; the recipient lists + their %s live in
`incentive_pool_distribution`). The monthly pool computation/payout is a
separate step (built next).

Recipient %s use the "enter % for some, split the remainder equally" rule:
recipients with an explicit pct keep it; the rest share (100 - sum_explicit)
equally.
"""
from helpers.resp_cache import cached  # pt.571
from fastapi import APIRouter, HTTPException, Query, Body
from fastapi.responses import Response
from typing import Optional, Dict, List, Any
from datetime import datetime, timezone
import calendar
import logging
import asyncio

from database import db
from helpers.branch_scope import normalize_branch

router = APIRouter(prefix="/api/incentive-pool", tags=["Incentive Pool"])
logger = logging.getLogger(__name__)

ALLOWED_ROLES = {"superadmin", "hr"}
# Wider set allowed to PULL the read-only payout sheet (HR + executive/accounting).
PAYOUT_ROLES = {"superadmin", "hr", "coo", "md", "chairman", "director"}
DIST_COLLECTION = "incentive_pool_distribution"
DIST_ID = "global"

# Designation keywords that qualify someone for the STORE support pool.
STORE_SUPPORT_KEYWORDS = ["MANAGER", "CASHIER", "GUEST RELATION"]
HO_BRANCH_KEYS = {"HO", "HEAD OFFICE"}

DEFAULT_SPLIT = {"split_direct_pct": 75.0, "split_store_pool_pct": 20.0, "split_ho_pool_pct": 5.0}


async def _verify(employee_id: str):
    u = await db.users.find_one({"employee_id": employee_id})
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") not in ALLOWED_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "Access denied. SuperAdmin or HR role required.")
    return u


def _is_store_support(designation: str) -> bool:
    d = (designation or "").upper()
    return any(k in d for k in STORE_SUPPORT_KEYWORDS)


async def _active_store_branches() -> List[str]:
    """Canonical names of active branches, excluding Head Office."""
    out = []
    async for b in db.branches.find({}):
        name = b.get("name")
        status = (b.get("status") or "active").lower()
        if not name or status == "inactive":
            continue
        canon = normalize_branch(name)
        if canon and canon.upper() not in HO_BRANCH_KEYS and canon not in out:
            out.append(canon)
    return sorted(out)


async def _candidates():
    """All active store staff grouped by canonical branch (with a `suggested`
    flag for likely support roles) + all active Head-Office staff."""
    store_branches = await _active_store_branches()
    store: Dict[str, list] = {b: [] for b in store_branches}
    ho: list = []
    async for u in db.users.find(
        {"status": {"$ne": "inactive"}},
        {"employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "role": 1},
    ):
        canon = normalize_branch(u.get("branch_id") or "")
        desig = u.get("designation") or ""
        person = {
            "employee_id": u.get("employee_id"),
            "name": u.get("name"),
            "designation": desig,
            "suggested": _is_store_support(desig),
        }
        if canon and canon.upper() in HO_BRANCH_KEYS:
            ho.append(person)
        elif canon in store:
            store[canon].append(person)
    # suggested support staff first, then the rest — both alphabetical
    for b in store:
        store[b].sort(key=lambda p: (not p["suggested"], p["name"] or ""))
    ho.sort(key=lambda p: (p["name"] or ""))
    return store, ho


async def _guest_relations_missing(dist: dict, show_test: bool = False) -> Dict[str, list]:
    """pt.647 — Guest Relations staff posted in a store who are NOT on that store's pool list. They earn on their own target
    like sales staff (pt.646); the pool share on top is HR's decision — 'Add' + a % on the pool screen. Nobody's share moves
    by itself. {branch: [{employee_id, name, designation}]}; test accounts only for a test-account caller."""
    from routes.sales_dashboard.core import GUEST_RELATIONS_RE
    cfg = dist.get("store_recipients") or {}
    out: Dict[str, list] = {}
    async for u in db.users.find({"status": {"$ne": "inactive"}, "is_active": {"$ne": False}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "is_test_account": 1}).sort("name", 1):
        if not GUEST_RELATIONS_RE.search((u.get("designation") or "").upper()) or (u.get("is_test_account") and not show_test):
            continue
        br = normalize_branch(u.get("branch_id") or "")
        if not br or br.upper() in HO_BRANCH_KEYS or any(str(r.get("employee_id")) == str(u.get("employee_id")) for r in cfg.get(br) or []):
            continue
        out.setdefault(br, []).append({"employee_id": u.get("employee_id"), "name": u.get("name"), "designation": u.get("designation") or ""})
    return out


@router.get("/config")
async def get_pool_config(employee_id: str = Query(...)):
    # pt.361 — Finance ledger viewers (107 / finance_ids) may open the page read-only to reach the Payout Sheet + adjustments
    from helpers.incentive_ledger import can_view_ledger
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "is_admin": 1, "is_test_account": 1})
    if not u:
        raise HTTPException(404, "User not found")
    can_edit = u.get("role") in ALLOWED_ROLES or bool(u.get("is_admin"))
    if not can_edit and not await can_view_ledger(employee_id):
        raise HTTPException(403, "Access denied. SuperAdmin or HR role required.")

    setting = await db.incentive_settings.find_one({"is_active": True}) or {}
    split = {
        "split_direct_pct": setting.get("split_direct_pct", DEFAULT_SPLIT["split_direct_pct"]),
        "split_store_pool_pct": setting.get("split_store_pool_pct", DEFAULT_SPLIT["split_store_pool_pct"]),
        "split_ho_pool_pct": setting.get("split_ho_pool_pct", DEFAULT_SPLIT["split_ho_pool_pct"]),
    }

    dist = await db[DIST_COLLECTION].find_one({"_id": DIST_ID}) or {}
    store_candidates, ho_candidates = await _candidates()

    return {
        "can_edit": can_edit,
        "split": split,
        "store_recipients": dist.get("store_recipients", {}),   # {branch: [{employee_id, pct}]}
        "ho_recipients": dist.get("ho_recipients", []),         # [{employee_id, pct}]
        "store_candidates": store_candidates,                   # {branch: [{employee_id, name, designation}]}
        "ho_candidates": ho_candidates,
        "guest_relations_missing": await _guest_relations_missing(dist, bool(u.get("is_test_account"))),   # pt.647
        "payout_email_recipients": dist.get("payout_email_recipients", []),
        "updated_at": dist.get("updated_at"),
        "updated_by": dist.get("updated_by"),
    }


@router.put("/config")
async def save_pool_config(employee_id: str = Query(...), payload: Dict = Body(...)):
    await _verify(employee_id)

    split = payload.get("split") or {}
    d = float(split.get("split_direct_pct", DEFAULT_SPLIT["split_direct_pct"]))
    s = float(split.get("split_store_pool_pct", DEFAULT_SPLIT["split_store_pool_pct"]))
    h = float(split.get("split_ho_pool_pct", DEFAULT_SPLIT["split_ho_pool_pct"]))
    for v in (d, s, h):
        if v < 0 or v > 100:
            raise HTTPException(400, "Split percentages must be between 0 and 100.")
    if abs((d + s + h) - 100.0) > 0.01:
        raise HTTPException(400, f"Split must total 100% (got {round(d + s + h, 2)}%).")

    # validate recipient %s don't exceed 100 within each group
    def _validate_pcts(items, label):
        total = sum(float(it.get("pct") or 0) for it in items)
        if total > 100.01:
            raise HTTPException(400, f"{label}: explicit %s total {round(total,2)}% (>100%).")

    store_recipients = payload.get("store_recipients") or {}
    ho_recipients = payload.get("ho_recipients") or []
    for br, items in store_recipients.items():
        _validate_pcts(items, f"Store {br}")
    _validate_pcts(ho_recipients, "Head Office")

    now = datetime.now(timezone.utc).isoformat()

    # split %s live on the active incentive setting
    await db.incentive_settings.update_many(
        {"is_active": True},
        {"$set": {"split_direct_pct": d, "split_store_pool_pct": s, "split_ho_pool_pct": h,
                  "common_pool_pct": round(s + h, 2), "updated_at": now}},
    )

    # recipients live in the distribution singleton
    await db[DIST_COLLECTION].update_one(
        {"_id": DIST_ID},
        {"$set": {"store_recipients": store_recipients, "ho_recipients": ho_recipients,
                  "updated_at": now, "updated_by": employee_id}},
        upsert=True,
    )

    return {"success": True, "split": {"split_direct_pct": d, "split_store_pool_pct": s, "split_ho_pool_pct": h}}


# ============================================================================
# Monthly Incentive Payout Sheet (v213.238, 27/06/2026)
# ----------------------------------------------------------------------------
# A ready-to-use, store-wise + employee-wise document for the accounting team.
# For the chosen month it shows, per salesperson, the GROSS incentive and its
# 3-way split (Direct take-home / Store pool / HO pool), then distributes each
# store's pool to that store's configured recipients and the company-wide HO
# pool to the HO recipients (using the same "explicit % else split remainder
# equally" rule as the config UI). Exportable to Excel and PDF.
# ============================================================================


def _effective_pcts(recipients: List[dict]) -> List[dict]:
    """Resolve each recipient's effective % within a pool group.
    Recipients with an explicit `pct` keep it; the rest share (100 - sum_explicit)
    equally. Returns [{employee_id, pct}]."""
    explicit_sum = sum(float(r.get("pct")) for r in recipients if r.get("pct") is not None)
    blanks = [r for r in recipients if r.get("pct") is None]
    remainder_each = (max(0.0, 100.0 - explicit_sum) / len(blanks)) if blanks else 0.0
    out = []
    for r in recipients:
        pct = float(r["pct"]) if r.get("pct") is not None else remainder_each
        out.append({"employee_id": r.get("employee_id"), "pct": round(pct, 4)})
    return out


async def _build_payout_data(year: int, month: int) -> dict:
    """Compute the full company payout sheet for (year, month).

    Mirrors the /sales-dashboard/performance incentive math exactly so the
    figures reconcile with the app: per-person target → achievement % →
    calc_incentive() → gross + store/HO pool contributions.
    """
    # Lazy import to avoid any circular import at module load.
    from routes.sales_dashboard.core import (
        aggregate_salespeople_performance,
        get_incentive_setting,
        calc_incentive,
        EMP_TARGETS_COL,
    )

    # Company-wide (unscoped) roster + per-person totals.
    sp_map, blocked_names = await aggregate_salespeople_performance(year, month, employee_id=None)

    # Targets keyed by CANONICAL employee name (resolved the SAME way the
    # aggregation resolves POS names), deduped to the most-recently-updated row.
    # v213.246 — a target stored under a POS spelling (e.g. 'NITHYALAKSHMI M')
    # now keys to the employee's canonical sp_map name, so spelling-keyed targets
    # are no longer missed (which had zeroed those sellers' eligibility). Shared
    # with Set-Targets / Performance Review / Incentive Audit so all reports agree.
    from helpers.salesperson_match import build_target_maps
    _raw_targets = await db[EMP_TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}).to_list(None)
    emp_sales_t, emp_gp_t, _ = await build_target_maps(db, _raw_targets)

    setting = await get_incentive_setting()
    split = {
        "split_direct_pct": setting.get("split_direct_pct", DEFAULT_SPLIT["split_direct_pct"]),
        "split_store_pool_pct": setting.get("split_store_pool_pct", DEFAULT_SPLIT["split_store_pool_pct"]),
        "split_ho_pool_pct": setting.get("split_ho_pool_pct", DEFAULT_SPLIT["split_ho_pool_pct"]),
    }

    # Name/id directory for display + recipient resolution.
    by_name: Dict[str, dict] = {}
    by_id: Dict[str, dict] = {}
    async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1}):
        nm = (u.get("name") or "").strip().upper()
        rec = {"employee_id": u.get("employee_id"), "name": u.get("name"), "designation": u.get("designation") or ""}
        if nm:
            by_name[nm] = rec
        if u.get("employee_id"):
            by_id[str(u["employee_id"])] = rec

    employees: List[dict] = []
    stores: Dict[str, dict] = {}
    for sp_name, s in sp_map.items():
        key = (sp_name or "").strip().upper()
        if key in blocked_names:
            continue
        sales_t = emp_sales_t.get(key, 0)
        gp_t = emp_gp_t.get(key, 0)
        if sales_t > 0:
            ach = (s["total_sales"] / sales_t * 100) if sales_t else 0
        elif gp_t > 0:
            ach = (s["total_profit"] / gp_t * 100) if gp_t else 0
        else:
            ach = 0
        inc = calc_incentive(ach, s, setting)
        gross = float(inc.get("gross_incentive") or 0)
        direct = float(inc.get("direct_to_staff") or 0)
        store_c = float(inc.get("store_pool_contribution") or 0)
        ho_c = float(inc.get("ho_pool_contribution") or 0)
        branch = normalize_branch(s.get("branch") or "") or (s.get("branch") or "")
        emp = {
            "employee_id": (by_name.get(key) or {}).get("employee_id"),
            "name": sp_name,
            "branch": branch,
            "total_sales": round(s["total_sales"], 2),
            "total_gp": round(s["total_profit"], 2),
            "gross_wt": round(float(s.get("total_gross_wt") or 0), 3),
            "achievement_pct": round(ach, 1),
            "eligible": bool(inc.get("eligible")),
            "gross": round(gross, 2),
            "direct": round(direct, 2),
            "store_pool": round(store_c, 2),
            "ho_pool": round(ho_c, 2),
        }
        employees.append(emp)
        st = stores.setdefault(branch, {
            "branch": branch, "employees_count": 0, "total_sales": 0.0, "total_gp": 0.0,
            "gross": 0.0, "direct": 0.0, "store_pool": 0.0, "ho_pool": 0.0,
        })
        st["employees_count"] += 1
        st["total_sales"] += s["total_sales"]
        st["total_gp"] += s["total_profit"]
        st["gross"] += gross
        st["direct"] += direct
        st["store_pool"] += store_c
        st["ho_pool"] += ho_c

    employees.sort(key=lambda e: (e["branch"], -e["gross"], e["name"]))

    # Distribute pools to configured recipients.
    dist = await db[DIST_COLLECTION].find_one({"_id": DIST_ID}) or {}
    store_recipients_cfg = dist.get("store_recipients", {}) or {}
    ho_recipients_cfg = dist.get("ho_recipients", []) or []

    def _recip_rows(cfg_list, pool_amount):
        eff = _effective_pcts(cfg_list)
        rows = []
        for r in eff:
            ref = by_id.get(str(r["employee_id"])) or {}
            rows.append({
                "employee_id": r["employee_id"],
                "name": ref.get("name") or r["employee_id"],
                "designation": ref.get("designation") or "",
                "pct": round(r["pct"], 2),
                "amount": round(pool_amount * r["pct"] / 100.0, 2),
            })
        return rows

    store_list = []
    for br, st in stores.items():
        st["total_sales"] = round(st["total_sales"], 2)
        st["total_gp"] = round(st["total_gp"], 2)
        st["gross"] = round(st["gross"], 2)
        st["direct"] = round(st["direct"], 2)
        st["store_pool"] = round(st["store_pool"], 2)
        st["ho_pool"] = round(st["ho_pool"], 2)
        st["recipients"] = _recip_rows(store_recipients_cfg.get(br, []), st["store_pool"])
        store_list.append(st)
    store_list.sort(key=lambda x: x["branch"])

    ho_pool_total = round(sum(e["ho_pool"] for e in employees), 2)
    ho_block = {
        "amount": ho_pool_total,
        "recipients": _recip_rows(ho_recipients_cfg, ho_pool_total),
    }

    totals = {
        "employees_count": len(employees),
        "eligible_count": sum(1 for e in employees if e["eligible"] and e["gross"] > 0),
        "gross": round(sum(e["gross"] for e in employees), 2),
        "direct": round(sum(e["direct"] for e in employees), 2),
        "store_pool": round(sum(e["store_pool"] for e in employees), 2),
        "ho_pool": ho_pool_total,
    }

    # Pool recipients who received a share but did NOT meet the direct 30%
    # eligibility — flagged for a leadership review before marking PAID.
    # "below_target" = a salesperson under the eligibility threshold;
    # "no_sales" = a recipient with no direct sales this month (e.g. support
    # staff / manager who is a pool recipient by design).
    perf_by_id = {str(e["employee_id"]): e for e in employees if e.get("employee_id")}
    below_target_recipients: List[dict] = []

    def _scan_recipients(recips, scope_label, pool_type):
        for r in recips:
            amt = float(r.get("amount") or 0)
            if amt <= 0:
                continue
            eid = str(r.get("employee_id"))
            perf = perf_by_id.get(eid)
            if perf is None:
                below_target_recipients.append({
                    "employee_id": r.get("employee_id"), "name": r.get("name"),
                    "scope": scope_label, "pool_type": pool_type,
                    "amount": round(amt, 2), "achievement_pct": None,
                    "eligible": None, "category": "no_sales",
                })
            elif not perf.get("eligible"):
                below_target_recipients.append({
                    "employee_id": r.get("employee_id"), "name": r.get("name"),
                    "scope": scope_label, "pool_type": pool_type,
                    "amount": round(amt, 2),
                    "achievement_pct": perf.get("achievement_pct"),
                    "eligible": False, "category": "below_target",
                })

    for st in store_list:
        _scan_recipients(st.get("recipients", []), st["branch"], "store")
    _scan_recipients(ho_block.get("recipients", []), "Head Office", "ho")
    below_target_recipients.sort(key=lambda x: -x["amount"])

    return {
        "year": year,
        "month": month,
        "period_label": datetime(year, month, 1).strftime("%B %Y"),
        "split": split,
        "totals": totals,
        "employees": employees,
        "stores": store_list,
        "ho_pool": ho_block,
        "below_target_recipients": below_target_recipients,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ── Lightweight TTL cache — the payout sheet is identical for every employee
# in a given month, so we don't recompute the whole company on each of the
# (up to ~78) self-serve pool-payout / leaderboard calls that a month's tab
# loads trigger. 60s is plenty for a live view.
import time as _time
_PAYOUT_CACHE: Dict[str, tuple] = {}
_PAYOUT_TTL = 60.0


async def _build_payout_data_cached(year: int, month: int) -> dict:
    k = f"{year}-{month}"
    now = _time.time()
    hit = _PAYOUT_CACHE.get(k)
    if hit and (now - hit[0]) < _PAYOUT_TTL:
        return hit[1]
    data = await _build_payout_data(year, month)
    _PAYOUT_CACHE[k] = (now, data)
    return data


def clear_payout_cache():
    """Invalidate the payout-sheet cache immediately — called when incentive-
    exempt barcodes / threshold change so pool payouts reflect the protected
    incentive GP without waiting for the TTL."""
    _PAYOUT_CACHE.clear()


@router.get("/pool-recipients")
async def pool_recipients(year: int = Query(...), month: int = Query(..., ge=1, le=12),
                          employee_id: str = Query(...)):
    """Read-only 'who receives a pool share this month' — each recipient's % and
    AED amount, plus the store pool total — SCOPED to the caller's branch(es):
    a branch director sees only their store(s); HQ (allowed=None) also sees the
    company-wide HO pool. Powers the Incentive Audit 'Pool recipients' panel and
    per-person payout breakdown. The %s are configured in Admin → Pool
    Distribution (this endpoint is view-only)."""
    from helpers.branch_scope import get_user_allowed_branches
    allowed = await get_user_allowed_branches(db, employee_id)  # None => all (HQ)
    allowed_norm = None if allowed is None else {normalize_branch(b) for b in allowed}
    data = await _build_payout_data_cached(year, month)
    dist = await db[DIST_COLLECTION].find_one({"_id": DIST_ID}) or {}
    meta_all = dist.get("store_recipients_meta") or {}
    missing: Dict[str, list] = {}
    if allowed_norm is None:   # pt.647 — HQ sees the Guest Relations staff who are not on their store's pool list (HR adds them)
        me = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "is_test_account": 1}) or {}
        missing = await _guest_relations_missing(dist, bool(me.get("is_test_account")))

    stores = []
    for st in data.get("stores", []):
        brn = normalize_branch(st.get("branch") or "")
        if allowed_norm is not None and brn not in allowed_norm:
            continue
        recips = st.get("recipients") or []
        gr = missing.pop(st.get("branch") or "", [])
        if not recips and not gr:
            continue
        m = meta_all.get(st.get("branch") or "")
        stores.append({
            "branch": st.get("branch"),
            "pool_total": round(float(st.get("store_pool") or 0), 2),
            "recipients": recips,
            "last_edited": ({"by_name": m.get("by_name"), "at": m.get("at")} if (m and allowed_norm is None) else None),
            "missing_guest_relations": gr,
        })
    for br, gr in missing.items():   # a store with no incentive earned yet this month
        stores.append({"branch": br, "pool_total": 0.0, "recipients": [], "last_edited": None, "missing_guest_relations": gr})
    stores.sort(key=lambda x: (x.get("branch") or ""))

    ho = None
    if allowed_norm is None:  # HO pool + its recipients are HQ-only
        hob = data.get("ho_pool") or {}
        if hob.get("recipients"):
            ho = {"pool_total": round(float(hob.get("amount") or 0), 2),
                  "recipients": hob.get("recipients") or []}

    return {
        "period_label": data.get("period_label"),
        "split": data.get("split"),
        "scoped": allowed_norm is not None,
        "stores": stores,
        "ho": ho,
    }


@router.put("/store-recipients")
async def update_store_recipients(employee_id: str = Query(...), payload: Dict = Body(...)):
    """HQ-only (SuperAdmin / HR / admin): set the pool-share %s for ONE store's
    recipients, edited inline from the Incentive Audit 'Pool recipients' panel.
    Explicit %s are written for the listed recipients; a blank/None % means that
    person shares the remainder equally (existing behaviour). Store total must be
    <= 100 (leftover pool stays unallocated). Clears the payout cache so the
    change reflects immediately across the audit / payout sheet."""
    actor = await _verify(employee_id)
    branch = (payload.get("branch") or "").strip()
    if not branch:
        raise HTTPException(400, "branch is required")
    if "." in branch:
        raise HTTPException(400, "Unsupported branch name")
    recips_in = payload.get("recipients") or []
    clean: List[dict] = []
    snapshot: List[dict] = []   # full after-state (name + new pct) for the audit log
    changes: List[dict] = []    # only the recipients whose % actually changed
    total = 0.0

    def _norm_pct(v):
        if v is None or v == "":
            return None
        try:
            return round(float(v), 4)
        except (TypeError, ValueError):
            return None

    for r in recips_in:
        eid = str(r.get("employee_id") or "").strip()
        if not eid:
            continue
        name = str(r.get("name") or "").strip() or eid
        old_pct = _norm_pct(r.get("old_pct"))
        pct = r.get("pct")
        if pct is None or pct == "":
            clean.append({"employee_id": eid})   # blank => shares remainder equally
            new_pct = None
        else:
            try:
                pv = round(float(pct), 4)
            except (TypeError, ValueError):
                raise HTTPException(400, f"Invalid % for {eid}")
            if pv < 0 or pv > 100:
                raise HTTPException(400, f"% for {eid} must be between 0 and 100")
            clean.append({"employee_id": eid, "pct": pv})
            total += pv
            new_pct = pv
        snapshot.append({"employee_id": eid, "name": name, "pct": new_pct})
        # A "change" = the displayed old % differs from the new % (tolerance 0.01).
        if abs((old_pct or 0.0) - (new_pct or 0.0)) > 0.01:
            changes.append({"employee_id": eid, "name": name, "old_pct": old_pct, "new_pct": new_pct})

    total = round(total, 2)
    if total > 100.0001:
        raise HTTPException(400, f"Store {branch} recipients total {total}% — cannot exceed 100%")

    now = datetime.now(timezone.utc).isoformat()
    editor_name = (actor.get("name") or actor.get("full_name")
                   or actor.get("display_name") or employee_id)
    await db[DIST_COLLECTION].update_one(
        {"_id": DIST_ID},
        {"$set": {
            f"store_recipients.{branch}": clean,
            # Per-store "last edited" stamp (for the quick caption on the panel).
            f"store_recipients_meta.{branch}": {"by": employee_id, "by_name": editor_name, "at": now},
            "updated_at": now, "updated_by": employee_id,
        }},
        upsert=True,
    )
    # Append to the immutable audit trail so HR can trace every distribution edit.
    try:
        await db["incentive_pool_audit"].insert_one({
            "branch": branch,
            "changed_by": employee_id,
            "changed_by_name": editor_name,
            "changed_at": now,
            "total_pct": total,
            "changes": changes,          # before -> after diff (only what moved)
            "recipients_after": snapshot,  # full after-state
        })
    except Exception as e:   # never fail the save because the log write hiccuped
        logger.warning("pool-audit log write failed for %s: %s", branch, e)

    clear_payout_cache()
    return {
        "success": True,
        "branch": branch,
        "total_pct": total,
        "changed_count": len(changes),
        "warning": None if abs(total - 100.0) < 0.01 else f"Store total is {total}% (not 100%); the leftover pool stays unallocated.",
    }


@router.get("/store-recipients/history")
async def store_recipients_history(branch: str = Query(...), employee_id: str = Query(...),
                                   limit: int = Query(50, ge=1, le=200)):
    """HQ-only (SuperAdmin / HR / admin): the full edit trace for ONE store's
    pool %s — every save recorded by `PUT /store-recipients`, newest first,
    each with who/when + the before→after diff. Powers the 'View history'
    link under each store card on the Incentive Audit Pool Recipients panel."""
    await _verify(employee_id)
    if "." in (branch or ""):
        raise HTTPException(400, "Unsupported branch name")
    cur = db["incentive_pool_audit"].find(
        {"branch": branch}, {"_id": 0}
    ).sort("changed_at", -1).limit(limit)
    events = await cur.to_list(length=limit)
    return {"branch": branch, "count": len(events), "events": events}


async def _slip_self_or_mgmt(requester_id: str, employee_id: str):
    """Self-serve gate: an employee may read their OWN pool figures; HR /
    executive roles may read anyone's. Mirrors the incentive-slip endpoint."""
    req = await db.users.find_one({"employee_id": str(requester_id)})
    if not req:
        raise HTTPException(404, "Requester not found")
    is_self = str(requester_id) == str(employee_id)
    is_mgmt = req.get("role") in SLIP_SELF_OR_MGMT or req.get("is_admin")
    if not (is_self or is_mgmt):
        raise HTTPException(403, "You can only view your own pool figures.")


@router.get("/my-pool-payout/{employee_id}")
async def my_pool_payout(employee_id: str, year: int = Query(...),
                         month: int = Query(..., ge=1, le=12),
                         requester_id: str = Query(...)):
    """An employee's SHARE RECEIVED from the common pool for a month — i.e.
    the store-pool + HO-pool amounts distributed BACK to them as a configured
    recipient (NOT their own contribution). Returns is_recipient=False / 0.0
    when they aren't a configured recipient that month."""
    await _slip_self_or_mgmt(requester_id, employee_id)
    data = await _build_payout_data_cached(year, month)
    store_recv = 0.0
    ho_recv = 0.0
    source_branches: set = set()   # store(s) this person's pool share came from
    for st in data.get("stores", []):
        for r in st.get("recipients", []):
            if str(r.get("employee_id")) == str(employee_id):
                store_recv += float(r.get("amount") or 0)
                if st.get("branch"):
                    source_branches.add(st["branch"])
    for r in (data.get("ho_pool") or {}).get("recipients", []):
        if str(r.get("employee_id")) == str(employee_id):
            ho_recv += float(r.get("amount") or 0)
    total = round(store_recv + ho_recv, 2)

    # Finalisation: has an admin marked this month's payout PAID for the
    # store(s) this recipient's share came from (or this employee directly)?
    # A store-level "Mark as PAID" writes an active incentive_settlements doc
    # keyed settle_key="branch:<BRANCH>" (kind=payout). An HO-pool-only
    # recipient (no store) is treated as finalised once the month's payout run
    # has begun being settled (HO pool is company-wide).
    finalised = False
    finalised_at = None
    finalised_by_name = None
    if total > 0:
        branch_norms = {normalize_branch(b) for b in source_branches if b}
        settle_or = [{"settle_key": f"emp:{str(employee_id)}"}]
        if branch_norms:
            settle_or.append({"branch_norm": {"$in": list(branch_norms)}})
        srec = await db["incentive_settlements"].find_one(
            {"kind": "payout", "year": year, "month": month, "active": True,
             "$or": settle_or},
            sort=[("settled_at", -1)],
        )
        if not srec and ho_recv > 0:
            srec = await db["incentive_settlements"].find_one(
                {"kind": "payout", "year": year, "month": month, "active": True},
                sort=[("settled_at", -1)],
            )
        if srec:
            finalised = True
            finalised_at = srec.get("settled_at")
            finalised_by_name = srec.get("settled_by_name")

    # pt.360 — books closed through <month>: the month is paid via payroll even without a settlement row
    from helpers.incentive_books import closed_info
    books_closed = await closed_info(year, month)
    if books_closed:
        finalised = True

    return {
        "employee_id": employee_id,
        "year": year,
        "month": month,
        "period_label": data.get("period_label"),
        "store_pool_received": round(store_recv, 2),
        "ho_pool_received": round(ho_recv, 2),
        "total_pool_received": total,
        "is_recipient": total > 0,
        "finalised": finalised,
        "finalised_at": finalised_at,
        "finalised_by_name": finalised_by_name,
        "finalised_note": books_closed["employee_note"] if books_closed else None,
        "books_closed": books_closed,
    }


@router.get("/leaderboard/{employee_id}")
async def branch_leaderboard(employee_id: str, year: int = Query(...),
                             month: int = Query(..., ge=1, le=12),
                             requester_id: str = Query(...)):
    """Privacy-safe branch leaderboard for an employee: their store's
    salespeople ranked by GP achievement %. Exposes ONLY rank / name /
    achievement % / gross weight (gm) — NO sales value or GP in AED."""
    await _slip_self_or_mgmt(requester_id, employee_id)
    data = await _build_payout_data_cached(year, month)
    employees = data.get("employees", [])
    me = next((e for e in employees if str(e.get("employee_id")) == str(employee_id)), None)
    branch = me["branch"] if me else None
    if not branch:
        # Fallback: resolve the viewer's branch from their user record so a
        # name-mismatch (no sales row) still shows their store's board.
        u = await db.users.find_one({"employee_id": str(employee_id)}, {"_id": 0, "branch_id": 1})
        branch = normalize_branch((u or {}).get("branch_id") or "") or None
    peers = [e for e in employees if branch and e.get("branch") == branch]
    peers.sort(key=lambda e: (-float(e.get("achievement_pct") or 0), e.get("name") or ""))

    # Previous-month ranks for the SAME branch, to show each person's
    # movement (▲/▼). Keyed by employee_id; None when they weren't on the
    # board last month (rendered as "new" by the client).
    prev_rank_by_id: Dict[str, int] = {}
    py, pm = (year - 1, 12) if month == 1 else (year, month - 1)
    try:
        prev_data = await _build_payout_data_cached(py, pm)
        prev_peers = [e for e in prev_data.get("employees", []) if branch and e.get("branch") == branch]
        prev_peers.sort(key=lambda e: (-float(e.get("achievement_pct") or 0), e.get("name") or ""))
        for i, e in enumerate(prev_peers):
            if e.get("employee_id"):
                prev_rank_by_id[str(e["employee_id"])] = i + 1
    except Exception:
        prev_rank_by_id = {}

    rows = []
    for i, e in enumerate(peers):
        rank = i + 1
        eid = e.get("employee_id")
        prev_rank = prev_rank_by_id.get(str(eid)) if eid else None
        # Positive delta = moved UP the board (prev rank number was larger).
        rank_delta = (prev_rank - rank) if prev_rank is not None else None
        rows.append({
            "rank": rank,
            "employee_id": eid,
            "name": e.get("name"),
            "achievement_pct": e.get("achievement_pct", 0),
            "gross_wt": e.get("gross_wt", 0),
            "is_me": str(eid) == str(employee_id),
            "prev_rank": prev_rank,
            "rank_delta": rank_delta,
        })
    return {
        "branch": branch,
        "period_label": data.get("period_label"),
        "count": len(rows),
        "rows": rows,
    }



def _build_payout_excel(data: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from io import BytesIO

    BRAND = "C04365"
    head_fill = PatternFill("solid", fgColor=BRAND)
    head_font = Font(color="FFFFFF", bold=True, size=11)
    bold = Font(bold=True)
    money = '#,##0.00'
    thin = Side(style="thin", color="E5E7EB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    wb = Workbook()
    sp = data["split"]

    def _style_header(ws, ncols):
        for col in range(1, ncols + 1):
            cell = ws.cell(row=1, column=col)
            cell.fill = head_fill
            cell.font = head_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

    # --- Sheet 1: Employee Payout ---
    ws = wb.active
    ws.title = "Employee Payout"
    cols = ["#", "Emp ID", "Name", "Branch", "Sales (AED)", "GP (AED)", "Ach %",
            f"Gross Incentive", f"Direct ({sp['split_direct_pct']:.0f}%)",
            f"Store Pool ({sp['split_store_pool_pct']:.0f}%)", f"HO Pool ({sp['split_ho_pool_pct']:.0f}%)"]
    has_adj = "adjustment" in (data.get("totals") or {})   # pt.361 — applied prior-month adjustments
    if has_adj:
        cols += ["Adjustment (prior months)", "Net Direct"]
    has_fine = "mistake_fines" in (data.get("totals") or {})   # pt.596
    if has_fine:
        cols += ["Fines deducted", "Fines carried to next month", "Payable after fines"]
    ws.append(cols)
    _style_header(ws, len(cols))
    for i, e in enumerate(data["employees"], start=1):
        ws.append([i, e["employee_id"] or "-", e["name"], e["branch"],
                   e["total_sales"], e["total_gp"], e["achievement_pct"],
                   e["gross"], e["direct"], e["store_pool"], e["ho_pool"]]
                  + ([e.get("adjustment", 0), e.get("net_direct", e["direct"])] if has_adj else [])
                  + ([e.get("mistake_fine", 0), e.get("fine_carried", 0), e.get("payable_after_fines", e.get("net_direct", e["direct"]))] if has_fine else []))
    t = data["totals"]
    ws.append(["", "", "TOTAL", "", "", "", "", t["gross"], t["direct"], t["store_pool"], t["ho_pool"]]
              + ([t.get("adjustment", 0), round(t["direct"] + t.get("adjustment", 0), 2)] if has_adj else [])
              + ([t["mistake_fines"], t["fines_carried"], round(t["direct"] + t.get("adjustment", 0) - t["mistake_fines"], 2)] if has_fine else []))
    last = ws.max_row
    for col in range(1, len(cols) + 1):
        ws.cell(row=last, column=col).font = bold
    for r in range(2, ws.max_row + 1):
        for c in range(5, len(cols) + 1):
            cell = ws.cell(row=r, column=c)
            if c != 7:  # Ach % column stays plain
                cell.number_format = money
    widths = [5, 9, 28, 16, 15, 14, 8, 16, 16, 16, 16] + ([22, 16] if has_adj else []) + ([14, 22, 18] if has_fine else [])
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + idx)].width = w
    ws.freeze_panes = "A2"

    # --- Sheet 2: Store Pool Distribution ---
    ws2 = wb.create_sheet("Store Pool")
    ws2.append([f"Store Pool Distribution — {data['period_label']}"])
    ws2.cell(row=1, column=1).font = Font(bold=True, size=13, color=BRAND)
    ws2.append([])
    for st in data["stores"]:
        hr = ws2.max_row + 1
        ws2.append([st["branch"], f"Store Pool: AED {st['store_pool']:,.2f}",
                    f"(Gross AED {st['gross']:,.2f} · {st['employees_count']} staff)"])
        for c in range(1, 4):
            ws2.cell(row=hr, column=c).font = bold
            ws2.cell(row=hr, column=c).fill = PatternFill("solid", fgColor="F8E8EC")
        ws2.append(["", "Recipient", "Designation", "Share %", "Amount (AED)"])
        for c in range(2, 6):
            ws2.cell(row=ws2.max_row, column=c).font = Font(bold=True, size=9, color="666666")
        if st["recipients"]:
            for rcp in st["recipients"]:
                ws2.append(["", f"{rcp['name']} ({rcp['employee_id']})", rcp["designation"], rcp["pct"], rcp["amount"]])
                ws2.cell(row=ws2.max_row, column=5).number_format = money
        else:
            ws2.append(["", "— No recipients configured (pool unallocated) —"])
        ws2.append([])
    for idx, w in enumerate([18, 32, 26, 10, 16], start=1):
        ws2.column_dimensions[chr(64 + idx)].width = w

    # --- Sheet 3: HO Pool Distribution ---
    ws3 = wb.create_sheet("HO Pool")
    ws3.append([f"Head-Office Pool Distribution — {data['period_label']}"])
    ws3.cell(row=1, column=1).font = Font(bold=True, size=13, color=BRAND)
    ws3.append([f"Total HO Pool: AED {data['ho_pool']['amount']:,.2f}"])
    ws3.cell(row=2, column=1).font = bold
    ws3.append([])
    ws3.append(["Recipient", "Designation", "Share %", "Amount (AED)"])
    _style_header(ws3, 4)
    # header is row 4 here — restyle it
    for col in range(1, 5):
        ws3.cell(row=1, column=col).fill = PatternFill(fill_type=None)
        ws3.cell(row=1, column=col).font = Font(bold=True, size=13, color=BRAND)
    hdr_row = 4
    for col in range(1, 5):
        cell = ws3.cell(row=hdr_row, column=col)
        cell.fill = head_fill
        cell.font = head_font
        cell.alignment = Alignment(horizontal="center")
    if data["ho_pool"]["recipients"]:
        for rcp in data["ho_pool"]["recipients"]:
            ws3.append([f"{rcp['name']} ({rcp['employee_id']})", rcp["designation"], rcp["pct"], rcp["amount"]])
            ws3.cell(row=ws3.max_row, column=4).number_format = money
    else:
        ws3.append(["— No HO recipients configured (pool unallocated) —"])
    for idx, w in enumerate([34, 26, 10, 16], start=1):
        ws3.column_dimensions[chr(64 + idx)].width = w

    # --- Sheet 4: Branch Summary (per-store totals) ---
    ws4 = wb.create_sheet("Branch Summary")
    bcols = ["Branch", "Staff", "Sales (AED)", "GP (AED)",
             f"Total Incentive ({sp['split_direct_pct']:.0f}%)",
             f"Store Pool ({sp['split_store_pool_pct']:.0f}%)",
             f"HO Pool ({sp['split_ho_pool_pct']:.0f}%)", "Gross Incentive"]
    ws4.append(bcols)
    _style_header(ws4, len(bcols))
    for st in data["stores"]:
        ws4.append([st["branch"], st["employees_count"], st["total_sales"], st["total_gp"],
                    st["direct"], st["store_pool"], st["ho_pool"], st["gross"]])
    tt = data["totals"]
    ws4.append(["TOTAL", tt["employees_count"], "", "", tt["direct"], tt["store_pool"], tt["ho_pool"], tt["gross"]])
    blast = ws4.max_row
    for col in range(1, len(bcols) + 1):
        ws4.cell(row=blast, column=col).font = bold
    for r in range(2, ws4.max_row + 1):
        for c in range(3, len(bcols) + 1):
            ws4.cell(row=r, column=c).number_format = money
    for idx, w in enumerate([16, 7, 16, 16, 18, 16, 14, 16], start=1):
        ws4.column_dimensions[chr(64 + idx)].width = w
    ws4.freeze_panes = "A2"

    # --- Sheet 5: Below-target pool recipients (leadership review) ---
    bt = data.get("below_target_recipients", [])
    ws5 = wb.create_sheet("Below Target")
    ws5.append([f"Pool Recipients Below the 30% Target — {data['period_label']}"])
    ws5.cell(row=1, column=1).font = Font(bold=True, size=13, color=BRAND)
    ws5.append(["Receive a common-pool share despite NOT meeting the direct 30% eligibility (or with no direct sales). Review before marking PAID."])
    ws5.cell(row=2, column=1).font = Font(italic=True, size=9, color="92400E")
    ws5.append([])
    bt_cols = ["Recipient", "Scope", "Pool", "GP Achievement", "Amount (AED)"]
    ws5.append(bt_cols)
    bt_hdr = ws5.max_row
    for col in range(1, len(bt_cols) + 1):
        cell = ws5.cell(row=bt_hdr, column=col)
        cell.fill = head_fill
        cell.font = head_font
        cell.alignment = Alignment(horizontal="center")
        cell.border = border
    if bt:
        for r in bt:
            ach = "No direct sales" if r.get("category") == "no_sales" else f"{(r.get('achievement_pct') or 0):.0f}%"
            ws5.append([f"{r['name']} ({r.get('employee_id') or '-'})", r.get("scope", ""),
                        "HO" if r.get("pool_type") == "ho" else "Store", ach, r.get("amount", 0)])
            ws5.cell(row=ws5.max_row, column=5).number_format = money
        ws5.append(["TOTAL", "", "", "", round(sum(x.get("amount", 0) for x in bt), 2)])
        ws5.cell(row=ws5.max_row, column=1).font = bold
        ws5.cell(row=ws5.max_row, column=5).font = bold
        ws5.cell(row=ws5.max_row, column=5).number_format = money
    else:
        ws5.append(["— No below-target pool recipients this month —"])
    for idx, w in enumerate([34, 16, 8, 18, 16], start=1):
        ws5.column_dimensions[chr(64 + idx)].width = w
    ws5.freeze_panes = "A5"

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_payout_pdf(data: dict) -> bytes:
    from io import BytesIO
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    BRAND = colors.HexColor("#C04365")
    BRAND_LIGHT = colors.HexColor("#FFF0F5")
    GRID = colors.HexColor("#E5E7EB")
    base = getSampleStyleSheet()
    title_st = ParagraphStyle("t", parent=base["Title"], fontSize=18, textColor=BRAND, alignment=0, spaceAfter=2)
    sub_st = ParagraphStyle("st", parent=base["Normal"], fontSize=10, textColor=colors.HexColor("#6B7280"), spaceAfter=8)
    sec_st = ParagraphStyle("se", parent=base["Heading2"], fontSize=12, textColor=colors.HexColor("#111827"), spaceBefore=10, spaceAfter=4)

    sp = data["split"]
    t = data["totals"]
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm, title="Incentive Payout Sheet", author="Nishka One")
    story: list = []
    story.append(Paragraph("Incentive Payout Sheet", title_st))
    story.append(Paragraph(
        f"{data['period_label']} · Split {sp['split_direct_pct']:.0f}% direct / "
        f"{sp['split_store_pool_pct']:.0f}% store / {sp['split_ho_pool_pct']:.0f}% HO · "
        f"Generated {datetime.now().strftime('%d/%m/%Y %H:%M')}", sub_st))

    # KPI strip
    kpis = [
        ("Employees", f"{t['employees_count']}"),
        ("Eligible", f"{t['eligible_count']}"),
        ("Gross (AED)", f"{t['gross']:,.0f}"),
        ("Direct (AED)", f"{t['direct']:,.0f}"),
        ("Store Pool (AED)", f"{t['store_pool']:,.0f}"),
        ("HO Pool (AED)", f"{t['ho_pool']:,.0f}"),
    ]
    kpi_tbl = Table([[Paragraph(f"<b>{l}</b>", sub_st) for l, _ in kpis],
                     [Paragraph(v, sec_st) for _, v in kpis]], hAlign="LEFT")
    kpi_tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, GRID), ("INNERGRID", (0, 0), (-1, -1), 0.25, GRID),
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_LIGHT),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(kpi_tbl)

    def _money(v):
        return f"{v:,.2f}"

    def _table(headers, rows, widths, total_row=None):
        body = [headers] + rows
        if total_row:
            body.append(total_row)
        tbl = Table(body, colWidths=[w * mm for w in widths], repeatRows=1, hAlign="LEFT")
        styles = [
            ("BACKGROUND", (0, 0), (-1, 0), BRAND), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"), ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.25, GRID),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]
        if total_row:
            styles.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
            styles.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FCE7EE")))
        tbl.setStyle(TableStyle(styles))
        return tbl

    # Branch summary
    story.append(Paragraph("Branch Summary", sec_st))
    b_headers = ["Branch", "Staff", "Sales", "GP",
                 f"Incentive {sp['split_direct_pct']:.0f}%", f"Store {sp['split_store_pool_pct']:.0f}%",
                 f"HO {sp['split_ho_pool_pct']:.0f}%", "Gross"]
    b_rows = []
    for st in data["stores"]:
        b_rows.append([(st["branch"] or "")[:14], str(st["employees_count"]), _money(st["total_sales"]),
                       _money(st["total_gp"]), _money(st["direct"]), _money(st["store_pool"]),
                       _money(st["ho_pool"]), _money(st["gross"])])
    b_total = ["TOTAL", str(t["employees_count"]), "", "", _money(t["direct"]),
               _money(t["store_pool"]), _money(t["ho_pool"]), _money(t["gross"])]
    story.append(_table(b_headers, b_rows, [34, 16, 36, 32, 34, 30, 26, 32], total_row=b_total))

    # Employee-wise table
    story.append(Paragraph("Employee-wise Payout", sec_st))
    e_headers = ["#", "ID", "Name", "Branch", "Sales", "GP", "Ach%", "Gross",
                 f"Direct {sp['split_direct_pct']:.0f}%", f"Store {sp['split_store_pool_pct']:.0f}%", f"HO {sp['split_ho_pool_pct']:.0f}%"]
    e_rows = []
    for i, e in enumerate(data["employees"], start=1):
        e_rows.append([str(i), e["employee_id"] or "-", (e["name"] or "")[:26], (e["branch"] or "")[:12],
                       _money(e["total_sales"]), _money(e["total_gp"]), f"{e['achievement_pct']:.0f}%",
                       _money(e["gross"]), _money(e["direct"]), _money(e["store_pool"]), _money(e["ho_pool"])])
    e_total = ["", "", "TOTAL", "", "", "", "", _money(t["gross"]), _money(t["direct"]), _money(t["store_pool"]), _money(t["ho_pool"])]
    story.append(_table(e_headers, e_rows, [8, 12, 50, 24, 26, 24, 13, 24, 26, 26, 24], total_row=e_total))

    # Store pool distribution
    story.append(Paragraph("Store Pool Distribution", sec_st))
    for st in data["stores"]:
        story.append(Spacer(1, 4))
        story.append(Paragraph(
            f"<b>{st['branch']}</b> — Store Pool AED {st['store_pool']:,.2f} "
            f"(Gross AED {st['gross']:,.2f} · {st['employees_count']} staff)", sub_st))
        if st["recipients"]:
            r_rows = [[r["name"][:34], (r["designation"] or "")[:26], f"{r['pct']:.2f}%", _money(r["amount"])]
                      for r in st["recipients"]]
            story.append(_table(["Recipient", "Designation", "Share %", "Amount"], r_rows, [70, 60, 24, 30]))
        else:
            story.append(Paragraph("<i>No recipients configured — pool unallocated.</i>", sub_st))

    # HO pool distribution
    story.append(Paragraph("Head-Office Pool Distribution", sec_st))
    story.append(Paragraph(f"<b>Total HO Pool AED {data['ho_pool']['amount']:,.2f}</b>", sub_st))
    if data["ho_pool"]["recipients"]:
        h_rows = [[r["name"][:34], (r["designation"] or "")[:26], f"{r['pct']:.2f}%", _money(r["amount"])]
                  for r in data["ho_pool"]["recipients"]]
        story.append(_table(["Recipient", "Designation", "Share %", "Amount"], h_rows, [70, 60, 24, 30]))
    else:
        story.append(Paragraph("<i>No HO recipients configured — pool unallocated.</i>", sub_st))

    # Below-target pool recipients (leadership review)
    bt = data.get("below_target_recipients", [])
    if bt:
        bt_total = sum(x.get("amount", 0) for x in bt)
        warn_st = ParagraphStyle("warn", parent=base["Normal"], fontSize=9,
                                 textColor=colors.HexColor("#92400E"), spaceAfter=6)
        story.append(Paragraph(
            f"Pool Recipients Below the 30% Target — {len(bt)} · AED {bt_total:,.2f}", sec_st))
        story.append(Paragraph(
            "These recipients receive a common-pool share this month even though they did NOT meet "
            "the direct 30% eligibility (or have no direct sales). Review before marking PAID.", warn_st))
        bt_rows = []
        for r in bt:
            ach = "No direct sales" if r.get("category") == "no_sales" else f"{(r.get('achievement_pct') or 0):.0f}%"
            bt_rows.append([(r["name"] or "")[:34], (r.get("scope") or "")[:16],
                            "HO" if r.get("pool_type") == "ho" else "Store", ach, _money(r.get("amount", 0))])
        story.append(_table(["Recipient", "Scope", "Pool", "GP Achievement", "Amount"],
                            bt_rows, [70, 40, 20, 40, 30]))

    doc.build(story)
    return buf.getvalue()


def _apply_adjustments_to_payout(data: dict, adj: dict) -> None:
    """pt.361 — fold an APPLIED prior-month adjustment into the payout rows (data is a fresh copy, never the cache)."""
    by_emp = {str(r["employee_id"]): round(float(r["amount"] or 0), 2) for r in adj.get("rows") or []}
    store_adj: Dict[str, float] = {}
    for e in data.get("employees") or []:
        a = by_emp.get(str(e.get("employee_id") or ""), 0.0)
        e["adjustment"] = a
        e["net_direct"] = round(float(e.get("direct") or 0) + a, 2)
        if a:
            store_adj[e.get("branch") or ""] = round(store_adj.get(e.get("branch") or "", 0.0) + a, 2)
    seen_emp = {str(e.get("employee_id") or "") for e in data.get("employees") or []}
    # people with an adjustment but no sales this month (leavers etc.) still need a line
    extra = [r for r in adj.get("rows") or [] if str(r["employee_id"]) not in seen_emp]
    for r in extra:
        (data.setdefault("employees", [])).append({"employee_id": r["employee_id"], "name": r.get("name"), "branch": r.get("branch") or "", "total_sales": 0, "total_gp": 0,
                                                   "gross_wt": 0, "achievement_pct": 0, "eligible": False, "gross": 0, "direct": 0, "store_pool": 0, "ho_pool": 0,
                                                   "adjustment": round(float(r["amount"] or 0), 2), "net_direct": round(float(r["amount"] or 0), 2)})
        store_adj[r.get("branch") or ""] = round(store_adj.get(r.get("branch") or "", 0.0) + float(r["amount"] or 0), 2)
    for st in data.get("stores") or []:
        st["adjustment"] = store_adj.pop(st["branch"], 0.0)
    for br, a in store_adj.items():
        if a:
            (data.setdefault("stores", [])).append({"branch": br, "employees_count": 0, "total_sales": 0, "total_gp": 0, "gross": 0, "direct": 0, "store_pool": 0, "ho_pool": 0, "recipients": [], "adjustment": a})
    data.setdefault("totals", {})["adjustment"] = round(float(adj.get("total") or 0), 2)


async def _apply_fines_to_payout(data: dict, year: int, month: int) -> None:
    """pt.596 — Fines column: deducted from the (net) direct incentive, the rest carried to next month — same numbers as the app."""
    from routes.mistake_fines import fine_balances
    rows = [e for e in data.get("employees") or [] if e.get("employee_id")]
    known = {str(e["employee_id"]): float(e.get("net_direct", e.get("direct")) or 0) for e in rows}
    fb = await fine_balances(f"{year:04d}-{month:02d}", known, set(known))
    tot = car = 0.0
    for e in rows:
        b = fb.get(str(e["employee_id"]))
        e["mistake_fine"] = b["deducted"] if b else 0.0
        e["fine_carried"] = b["carried_out"] if b else 0.0
        e["payable_after_fines"] = round(known[str(e["employee_id"])] - e["mistake_fine"], 2)
        tot, car = tot + e["mistake_fine"], car + e["fine_carried"]
    data.setdefault("totals", {})["mistake_fines"] = round(tot, 2)
    data["totals"]["fines_carried"] = round(car, 2)


@router.get("/payout-sheet")
async def payout_sheet(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    employee_id: str = Query(...),
    format: str = Query("json", description="json | excel | pdf"),
):
    """Monthly incentive payout sheet (store-wise + employee-wise) with the
    75/20/5 split and pool distribution. JSON for preview; excel/pdf to download."""
    u = await db.users.find_one({"employee_id": employee_id})
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") not in PAYOUT_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "Access denied. Executive / HR role required to view payout sheets.")

    data = await _build_payout_data(year, month)
    from helpers.incentive_books import closed_info
    data["books_closed"] = await closed_info(year, month)
    # pt.361 — prior-month adjustments (Finance / HR / 007 / SuperAdmin). Applied ones change the payable for everyone.
    from helpers.incentive_ledger import can_view_ledger, applied_doc
    adj = await applied_doc(year, month)
    if adj:
        _apply_adjustments_to_payout(data, adj)
        data["prior_adjustments"] = {**adj, "applied": True}
    elif await can_view_ledger(employee_id):
        from helpers.incentive_ledger import prior_adjustments
        data["prior_adjustments"] = await prior_adjustments(year, month)
    else:
        data["prior_adjustments"] = None
    await _apply_fines_to_payout(data, year, month)

    fmt = (format or "json").lower()
    if fmt == "excel":
        content = await asyncio.to_thread(_build_payout_excel, data)
        fname = f"incentive_payout_{year}-{month:02d}.xlsx"
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )
    if fmt == "pdf":
        content = await asyncio.to_thread(_build_payout_pdf, data)
        fname = f"incentive_payout_{year}-{month:02d}.pdf"
        return Response(
            content=content, media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )
    return data


# ── 3-way reconciliation safety-check: Staff Card ↔ Incentive Audit ↔ Payout Sheet ──
async def _build_reconciliation(year: int, month: int) -> dict:
    """pt.358 — recompute every salesperson three independent ways and compare GP,
    achievement % and the DIRECT (75 %) incentive:
      • Staff Card  — what the person sees on My Performance (/v2/dashboard path)
      • Audit       — /sales-dashboard/incentive-audit (own per-seller roll-up)
      • Payout      — the Payout Sheet (aggregate_salespeople_performance)
    Matched by employee_id; a person missing from one source is listed under
    `missing` (not a mismatch). Also reports capped bills still open for the
    month, since those make every surface read low until reviewed — a warn-only
    self-audit before Accounts release payments."""
    from routes.sales_dashboard.incentive import incentive_audit
    from routes.sales_dashboard.dashboard import staff_card_rows
    from helpers.gp_flags import month_range, open_capped_rows

    frm, to = month_range(year, month)
    payout, audit, cards, capped = await asyncio.gather(
        _build_payout_data(year, month),
        incentive_audit(year=year, month=month, branch=None, min_topup_aed=0.0, employee_id=None),
        staff_card_rows(year, month),
        open_capped_rows({"date": {"$gte": frm, "$lte": to}}),
    )
    payout_by_id: Dict[str, dict] = {}
    for e in payout.get("employees", []):
        eid = str(e.get("employee_id") or "")
        if eid:
            payout_by_id[eid] = {"name": e.get("name"), "branch": e.get("branch"), "gp": round(float(e.get("total_gp") or 0), 2),
                                 "ach": round(float(e.get("achievement_pct") or 0), 1), "direct": round(float(e.get("direct") or 0), 2)}

    audit_by_id: Dict[str, dict] = {}
    for s in audit.get("salespeople", []):
        eid = str(s.get("employee_id") or "")
        if not eid or not (s.get("total_bills") or 0):
            continue
        a = audit_by_id.setdefault(eid, {"name": s.get("name"), "branch": s.get("branch"), "gp": 0.0, "ach": round(float(s.get("achievement_pct") or 0), 1), "direct": 0.0})
        a["gp"] = round(a["gp"] + float(s.get("total_gp") or 0), 2)
        a["direct"] = round(a["direct"] + float(s.get("direct_now") or 0), 2)

    card_by_id: Dict[str, dict] = {}
    for c in cards.values():
        eid = str(c.get("employee_id") or "")
        if eid:
            k = card_by_id.setdefault(eid, {"name": c["name"], "branch": c["branch"], "gp": 0.0, "ach": c["achievement_pct"], "direct": 0.0})
            k["gp"] = round(k["gp"] + c["gp"], 2)
            k["direct"] = round(k["direct"] + c["direct"], 2)

    TOL = 1.0      # AED — absorbs per-row rounding when aliased spellings are summed
    ACH_TOL = 0.15  # percentage points (each source rounds to 1 dp)
    rows: List[dict] = []
    mismatches: List[dict] = []
    missing: List[dict] = []
    totals = {"card": 0.0, "audit": 0.0, "payout": 0.0}
    for eid in sorted(set(payout_by_id) | set(audit_by_id) | set(card_by_id)):
        p, a, c = payout_by_id.get(eid), audit_by_id.get(eid), card_by_id.get(eid)
        base = p or a or c
        if not (p and a and c):
            missing.append({"employee_id": eid, "name": base["name"], "branch": base["branch"],
                            "missing_from": [n for n, v in (("staff_card", c), ("audit", a), ("payout", p)) if not v]})
            continue
        issues = []
        if max(p["gp"], a["gp"], c["gp"]) - min(p["gp"], a["gp"], c["gp"]) > TOL:
            issues.append("gp")
        if max(p["ach"], a["ach"], c["ach"]) - min(p["ach"], a["ach"], c["ach"]) > ACH_TOL:
            issues.append("achievement")
        if max(p["direct"], a["direct"], c["direct"]) - min(p["direct"], a["direct"], c["direct"]) > TOL:
            issues.append("direct")
        row = {"employee_id": eid, "name": p["name"], "branch": p["branch"],
               "card_gp": c["gp"], "audit_gp": a["gp"], "payout_gp": p["gp"],
               "card_ach": c["ach"], "audit_ach": a["ach"], "payout_ach": p["ach"],
               "card_direct": c["direct"], "audit_direct": a["direct"], "payout_direct": p["direct"],
               "diff": round(p["direct"] - a["direct"], 2), "issues": issues, "status": "mismatch" if issues else "ok"}
        rows.append(row)
        totals["card"] += c["direct"]
        totals["audit"] += a["direct"]
        totals["payout"] += p["direct"]
        if issues:
            mismatches.append(row)
    mismatches.sort(key=lambda x: -max(abs(x["card_direct"] - x["payout_direct"]), abs(x["audit_direct"] - x["payout_direct"]), abs(x["card_gp"] - x["payout_gp"])))

    by_branch: Dict[str, dict] = {}
    for r in capped:
        b = by_branch.setdefault(r.get("branch") or "?", {"count": 0, "excluded_gp": 0.0})
        b["count"] += 1
        b["excluded_gp"] = round(b["excluded_gp"] + float(r.get("excluded_profit") or 0), 2)

    return {
        "year": year,
        "month": month,
        "period_label": payout.get("period_label"),
        "sources": ["staff_card", "audit", "payout"],
        "reconciled": len(mismatches) == 0,
        "checked_count": len(rows),
        "mismatch_count": len(mismatches),
        "tolerance_aed": TOL,
        "tolerance_pct_points": ACH_TOL,
        "payout_matched_direct_total": round(totals["payout"], 2),
        "audit_matched_direct_total": round(totals["audit"], 2),
        "card_matched_direct_total": round(totals["card"], 2),
        "matched_total_diff": round(totals["payout"] - totals["audit"], 2),
        "payout_employees": len(payout.get("employees", [])),
        "audit_salespeople": len(audit.get("salespeople", [])),
        "card_salespeople": len(card_by_id),
        "rows": rows,
        "mismatches": mismatches,
        "missing": missing,
        "open_capped_bills": {"count": len(capped), "excluded_gp": round(sum(float(r.get("excluded_profit") or 0) for r in capped), 2), "by_branch": by_branch,
                              "bills": [{"invoice_no": r.get("invoice_no"), "date": r.get("date"), "branch": r.get("branch"), "sales_person": r.get("sales_person"),
                                         "excluded_profit": r.get("excluded_profit"), "upload_batch_id": r.get("upload_batch_id")} for r in capped[:50]]},
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _scope_reconciliation(data: dict, allowed: set) -> dict:
    """Keep only rows / mismatches / missing / capped bills in the viewer's branches (director scope)."""
    from helpers.branch_scope import normalize_branch

    def keep(r):
        return (normalize_branch(r.get("branch") or "") or r.get("branch")) in allowed

    rows = [r for r in data["rows"] if keep(r)]
    mismatches = [r for r in data["mismatches"] if keep(r)]
    missing = [r for r in data["missing"] if keep(r)]
    capped = data["open_capped_bills"]
    bills = [b for b in capped["bills"] if keep(b)]
    by_branch = {b: v for b, v in capped["by_branch"].items() if (normalize_branch(b) or b) in allowed}
    return {
        **data, "scope": sorted(allowed), "rows": rows, "mismatches": mismatches, "missing": missing,
        "reconciled": len(mismatches) == 0, "checked_count": len(rows), "mismatch_count": len(mismatches),
        "payout_matched_direct_total": round(sum(r["payout_direct"] for r in rows), 2),
        "audit_matched_direct_total": round(sum(r["audit_direct"] for r in rows), 2),
        "card_matched_direct_total": round(sum(r["card_direct"] for r in rows), 2),
        "matched_total_diff": round(sum(r["payout_direct"] - r["audit_direct"] for r in rows), 2),
        "open_capped_bills": {"count": sum(v["count"] for v in by_branch.values()),
                              "excluded_gp": round(sum(v["excluded_gp"] for v in by_branch.values()), 2), "by_branch": by_branch, "bills": bills},
    }


@router.get("/books-closed")
async def books_closed_get(employee_id: Optional[str] = Query(None)):
    """pt.360 — the "books closed through" cutoff (any signed-in user; employees use it for the Final — paid tag).
    `can_edit` tells the portal whether this viewer may close / reopen (Finance 107 · HR · 007 · SuperAdmin · execs)."""
    from helpers import incentive_books as ib
    ct = await ib.get_closed_through()
    return {"closed_through": ct, "label": ib.label(ct["year"], ct["month"]) if ct else None,
            "can_edit": await _can_close_books(employee_id) if employee_id else False}


async def _can_close_books(employee_id: str) -> bool:
    from helpers.incentive_ledger import can_view_ledger
    u = await db.users.find_one({"employee_id": str(employee_id)}, {"_id": 0, "role": 1, "is_admin": 1})
    if not u:
        return False
    if (u.get("role") or "").lower() in {"superadmin", "hr", "coo", "md", "chairman"} or u.get("is_admin"):
        return True
    return await can_view_ledger(employee_id)


@router.put("/books-closed")
async def books_closed_put(body: Dict[str, Any] = Body(...)):
    """Set / clear the cutoff. Finance-level roles only (HR, COO, MD, Chairman, SuperAdmin, portal admins, Finance 107)."""
    from helpers import incentive_books as ib
    eid = str(body.get("employee_id") or "").strip()
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1})
    if not u:
        raise HTTPException(404, "User not found")
    if not await _can_close_books(eid):
        raise HTTPException(403, "Only Finance / HR / executives can close or reopen incentive books.")
    year, month = body.get("year"), body.get("month")
    if year and month:
        year, month = int(year), int(month)
        if not (1 <= month <= 12) or year < 2024:
            raise HTTPException(422, "Invalid month")
        now = datetime.now(timezone.utc)
        if (year, month) >= (now.year, now.month):
            raise HTTPException(422, "You can only close months that have already ended.")
    doc = await ib.set_closed_through(year, month, u, body.get("note") or "")
    clear_payout_cache()
    return {"closed_through": doc, "label": ib.label(doc["year"], doc["month"]) if doc else None}


@router.get("/prior-adjustments")
async def prior_adjustments_get(year: int = Query(...), month: int = Query(..., ge=1, le=12), employee_id: str = Query(...), refresh: bool = Query(False)):
    """pt.361 — net difference of closed months not yet applied, for the Payout Sheet of (year, month). Finance-level viewers only."""
    from helpers.incentive_ledger import can_view_ledger, prior_adjustments
    if not await can_view_ledger(employee_id):
        raise HTTPException(403, "Only Finance / HR / 007 / SuperAdmin can see prior-month adjustments.")
    return {"year": year, "month": month, "prior_adjustments": await prior_adjustments(year, month, force=refresh)}


@router.post("/prior-adjustments/apply")
async def prior_adjustments_apply(body: Dict[str, Any] = Body(...)):
    from helpers.incentive_ledger import can_view_ledger, apply_adjustments
    eid = str(body.get("employee_id") or "")
    if not await can_view_ledger(eid):
        raise HTTPException(403, "Only Finance / HR / 007 / SuperAdmin can apply prior-month adjustments.")
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1}) or {"employee_id": eid}
    try:
        doc = await apply_adjustments(int(body.get("year")), int(body.get("month")), u)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "prior_adjustments": doc}


@router.post("/prior-adjustments/undo")
async def prior_adjustments_undo(body: Dict[str, Any] = Body(...)):
    from helpers.incentive_ledger import can_view_ledger, undo_adjustments
    eid = str(body.get("employee_id") or "")
    if not await can_view_ledger(eid):
        raise HTTPException(403, "Only Finance / HR / 007 / SuperAdmin can undo prior-month adjustments.")
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1}) or {"employee_id": eid}
    try:
        return await undo_adjustments(int(body.get("year")), int(body.get("month")), u)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/reconciliation")
async def reconciliation(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    employee_id: str = Query(...),
):
    """pt.358 one-tap 3-way check (Staff Card ↔ Incentive Audit ↔ Payout Sheet) — warn-only
    safety net before Accounts release incentives. Branch-scoped for directors; HQ roles see all."""
    u = await db.users.find_one({"employee_id": employee_id})
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") not in PAYOUT_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "Access denied. Executive / HR role required.")
    from helpers.incentive_books import closed_info
    books_closed = await closed_info(year, month)
    if books_closed:
        # pt.360 — closed month: informational only, nothing left to release
        return {"year": year, "month": month, "period_label": datetime(year, month, 1).strftime("%B %Y"), "sources": ["staff_card", "audit", "payout"],
                "reconciled": True, "checked_count": 0, "mismatch_count": 0, "rows": [], "mismatches": [], "missing": [],
                "payout_matched_direct_total": 0, "audit_matched_direct_total": 0, "card_matched_direct_total": 0, "matched_total_diff": 0,
                "open_capped_bills": {"count": 0, "excluded_gp": 0, "by_branch": {}, "bills": []}, "books_closed": books_closed,
                "scope": "all", "generated_at": datetime.now(timezone.utc).isoformat()}
    data = await _build_reconciliation(year, month)
    from helpers.branch_scope import get_user_allowed_branches
    allowed = await get_user_allowed_branches(db, employee_id)
    if allowed is None:
        return {**data, "scope": "all"}
    return _scope_reconciliation(data, set(allowed))


# ── Payout ↔ Settlements (marked PAID) reconciliation ──────────────────────
async def _build_settlement_reconciliation(year: int, month: int) -> dict:
    """Compare the Payout Sheet's per-store amount (Direct + Store Pool — the
    exact figure the 'Mark as PAID' flow settles) against what has ACTUALLY
    been marked PAID this month, so Accounts can confirm they released exactly
    the sheet before/after payment. HO pool is reported separately (it is
    distributed via the HO process, not the store settlement flow).
    Uses the 60s-cached payout build so the sidebar badge stays snappy."""
    payout = await _build_payout_data_cached(year, month)

    expected: Dict[str, dict] = {}   # branch_norm -> {branch, expected}
    for st in payout.get("stores", []):
        br = st.get("branch") or ""
        bn = normalize_branch(br)
        expected[bn] = {"branch": br,
                        "expected": round((st.get("direct") or 0) + (st.get("store_pool") or 0), 2)}

    paid: Dict[str, dict] = {}
    async for d in db["incentive_settlements"].find(
        {"kind": "payout", "year": year, "month": month, "active": True}
    ):
        bn = d.get("branch_norm") or normalize_branch(d.get("branch") or "")
        if not bn:
            continue
        cur = paid.setdefault(bn, {"amount": 0.0, "settled_at": None, "settled_by_name": None})
        cur["amount"] = round(cur["amount"] + float(d.get("amount") or 0), 2)
        cur["settled_at"] = d.get("settled_at")
        cur["settled_by_name"] = d.get("settled_by_name")

    TOL = 0.5
    rows: List[dict] = []
    sheet_total = 0.0
    paid_total = 0.0
    for bn in sorted(set(expected) | set(paid)):
        exp = expected.get(bn, {}).get("expected", 0.0)
        br = expected.get(bn, {}).get("branch") or bn
        pd = paid.get(bn, {})
        pa = float(pd.get("amount", 0.0))
        diff = round(pa - exp, 2)
        if pa <= 0:
            status = "outstanding"
        elif diff > TOL:
            status = "over"
        elif diff < -TOL:
            status = "partial"
        else:
            status = "paid"
        rows.append({
            "branch": br, "expected": round(exp, 2), "paid": round(pa, 2),
            "outstanding": round(exp - pa, 2), "diff": diff, "status": status,
            "settled_at": pd.get("settled_at"), "settled_by_name": pd.get("settled_by_name"),
        })
        sheet_total += exp
        paid_total += pa

    stores_with_exp = [r for r in rows if r["expected"] > 0]
    reconciled = bool(stores_with_exp) and all(r["status"] == "paid" for r in stores_with_exp)
    return {
        "year": year, "month": month,
        "period_label": payout.get("period_label"),
        "rows": rows,
        "sheet_total": round(sheet_total, 2),
        "paid_total": round(paid_total, 2),
        "outstanding_total": round(sheet_total - paid_total, 2),
        "ho_pool_amount": round(payout.get("ho_pool", {}).get("amount") or 0, 2),
        "reconciled": reconciled,
        "outstanding_count": sum(1 for r in rows if r["status"] in ("outstanding", "partial")),
        "over_count": sum(1 for r in rows if r["status"] == "over"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/settlement-reconciliation")
@cached("sales", 300)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def settlement_reconciliation(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    employee_id: str = Query(...),
):
    """Payout Sheet vs amounts marked PAID — a release safety-net for Accounts."""
    u = await db.users.find_one({"employee_id": employee_id})
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") not in PAYOUT_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "Access denied. Executive / HR role required.")
    return await _build_settlement_reconciliation(year, month)
async def email_payout_sheet(
    employee_id: str = Query(...),
    payload: Dict = Body(...),
):
    """Generate the month's Excel + PDF payout sheet and email BOTH to the
    Accounts team in one message. Recipients are saved for next time. On preview
    pods (SAFETY_MODE) the send is suppressed by the email service (no live mail)."""
    u = await db.users.find_one({"employee_id": employee_id})
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") not in PAYOUT_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "Access denied. Executive / HR role required.")

    year = int(payload.get("year"))
    month = int(payload.get("month"))
    if month < 1 or month > 12:
        raise HTTPException(400, "month must be 1..12")

    # Parse + validate recipients (accept list or comma/space/semicolon string).
    raw = payload.get("recipients")
    if isinstance(raw, str):
        raw = [p for p in raw.replace(";", ",").replace(" ", ",").split(",")]
    recipients = [r.strip() for r in (raw or []) if r and "@" in r]
    if not recipients:
        raise HTTPException(400, "Provide at least one valid email recipient.")

    data = await _build_payout_data(year, month)
    await _apply_fines_to_payout(data, year, month)   # pt.596
    xlsx = await asyncio.to_thread(_build_payout_excel, data)
    pdf = await asyncio.to_thread(_build_payout_pdf, data)

    t = data["totals"]
    sp = data["split"]
    html = (
        f"<div style='font-family:Arial,sans-serif;color:#1A1A1A'>"
        f"<h2 style='color:#C04365;margin:0 0 8px'>Nishka Jewellery — Incentive Payout Sheet</h2>"
        f"<p style='margin:0 0 12px;color:#555'>Period: <b>{data['period_label']}</b> · "
        f"Split {sp['split_direct_pct']:.0f}% direct / {sp['split_store_pool_pct']:.0f}% store / {sp['split_ho_pool_pct']:.0f}% HO</p>"
        f"<table style='border-collapse:collapse;font-size:14px'>"
        f"<tr><td style='padding:4px 12px'>Employees</td><td style='padding:4px 12px;font-weight:700'>{t['employees_count']} ({t['eligible_count']} eligible)</td></tr>"
        f"<tr><td style='padding:4px 12px'>Gross incentive</td><td style='padding:4px 12px;font-weight:700'>AED {t['gross']:,.2f}</td></tr>"
        f"<tr><td style='padding:4px 12px'>Direct take-home</td><td style='padding:4px 12px;font-weight:700'>AED {t['direct']:,.2f}</td></tr>"
        f"<tr><td style='padding:4px 12px'>Store pool</td><td style='padding:4px 12px;font-weight:700'>AED {t['store_pool']:,.2f}</td></tr>"
        f"<tr><td style='padding:4px 12px'>HO pool</td><td style='padding:4px 12px;font-weight:700'>AED {t['ho_pool']:,.2f}</td></tr>"
        f"</table>"
        f"<p style='margin:14px 0 0;color:#777;font-size:12px'>Attached: full employee-wise + store-wise sheet (Excel) and a printable PDF. "
        f"Automated message — please do not reply.</p></div>"
    )
    fname = f"incentive_payout_{year}-{month:02d}"

    from routes.email_service import send_email_with_attachments
    result = await send_email_with_attachments(
        to_emails=recipients,
        subject=f"Nishka Incentive Payout Sheet — {data['period_label']}",
        html_body=html,
        attachments=[
            (f"{fname}.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            (f"{fname}.pdf", pdf, "application/pdf"),
        ],
    )

    # Persist the recipient list for next time (even if the send was suppressed).
    await db[DIST_COLLECTION].update_one(
        {"_id": DIST_ID},
        {"$set": {"payout_email_recipients": recipients,
                  "payout_email_updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )

    if result.get("suppressed"):
        return {"success": True, "suppressed": True, "recipients": recipients,
                "message": "Preview (Safety Mode): email NOT sent to avoid live mail. Recipients saved. "
                           "Sends for real on production."}
    if not result.get("success"):
        raise HTTPException(502, result.get("error") or "Email send failed.")
    return {"success": True, "recipients": recipients, "message": result.get("message")}



# ==========================================================================
# Per-salesperson INCENTIVE SLIP (v213.242)
# One-page private statement of a single employee's own 75% take-home
# breakdown. Employees self-serve their OWN slip from the app; HR / executives
# can bulk-generate all staff slips (one page each) from the portal.
# ==========================================================================

SLIP_SELF_OR_MGMT = PAYOUT_ROLES  # management roles that may pull anyone's slip


async def _compute_slips(year: int, month: int, only_employee_id: str = None,
                         branch: str = None) -> tuple:
    """Compute per-employee incentive slips using the SAME math as the payout
    sheet (target -> achievement -> calc_incentive -> 75/20/5 split), keeping
    the full component breakdown so the slip can show gold/other/bills/pieces."""
    from routes.sales_dashboard.core import (
        aggregate_salespeople_performance, get_incentive_setting, calc_incentive,
        EMP_TARGETS_COL,
    )
    sp_map, blocked_names = await aggregate_salespeople_performance(year, month, employee_id=None)

    from helpers.salesperson_match import build_target_maps
    _slip_targets = await db[EMP_TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}).to_list(None)
    emp_sales_t, emp_gp_t, _ = await build_target_maps(db, _slip_targets)

    setting = await get_incentive_setting()
    split = {
        "split_direct_pct": setting.get("split_direct_pct", DEFAULT_SPLIT["split_direct_pct"]),
        "split_store_pool_pct": setting.get("split_store_pool_pct", DEFAULT_SPLIT["split_store_pool_pct"]),
        "split_ho_pool_pct": setting.get("split_ho_pool_pct", DEFAULT_SPLIT["split_ho_pool_pct"]),
    }
    sd_rate = float(setting.get("special_duty_aed_per_day") or 0)

    by_name: Dict[str, dict] = {}
    async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1}):
        nm = (u.get("name") or "").strip().upper()
        if nm:
            by_name[nm] = u

    target_name = None
    if only_employee_id:
        ut = await db.users.find_one({"employee_id": str(only_employee_id)}, {"_id": 0, "name": 1})
        if not ut:
            raise HTTPException(404, "Employee not found")
        target_name = (ut.get("name") or "").strip().upper()

    period_label = datetime(year, month, 1).strftime("%B %Y")
    br_norm = normalize_branch(branch) if branch else None

    slips: List[dict] = []
    for sp_name, s in sp_map.items():
        key = (sp_name or "").strip().upper()
        if key in blocked_names:
            continue
        if only_employee_id and key != target_name:
            continue
        emp_branch = normalize_branch(s.get("branch") or "") or (s.get("branch") or "")
        if br_norm and normalize_branch(emp_branch) != br_norm:
            continue

        sales_t = emp_sales_t.get(key, 0)
        gp_t = emp_gp_t.get(key, 0)
        if sales_t > 0:
            target = sales_t
            ach = s["total_sales"] / sales_t * 100
            metric = "sales"
        elif gp_t > 0:
            target = gp_t
            ach = (s["total_profit"] / gp_t * 100) if gp_t else 0
            metric = "gp"
        else:
            target = 0
            ach = 0
            metric = "none"

        inc = calc_incentive(ach, s, setting)
        emp_ref = by_name.get(key) or {}
        emp_id = emp_ref.get("employee_id")

        sd_days = 0
        if emp_id:
            sd_doc = await db["special_duty_log"].find_one(
                {"employee_id": str(emp_id), "year": year, "month": month}, {"_id": 0, "days": 1})
            sd_days = (sd_doc or {}).get("days", 0) or 0
        sd_aed = round(sd_days * sd_rate, 2)

        direct = float(inc.get("direct_to_staff") or 0)
        gross = float(inc.get("gross_incentive") or 0)
        diamond = float(inc.get("diamond_incentive") or 0)
        precious = float(inc.get("precious_incentive") or 0)
        uncut = float(inc.get("uncut_incentive") or 0)

        slips.append({
            "employee_id": emp_id, "name": sp_name, "branch": emp_branch,
            "designation": emp_ref.get("designation") or "",
            "year": year, "month": month, "period_label": period_label,
            "target_metric": metric, "target_amount": round(target, 2),
            "sales_target": round(sales_t, 2), "gp_target": round(gp_t, 2),
            "total_sales": round(s["total_sales"], 2), "total_gp": round(s["total_profit"], 2),
            "promo_adjustment": round(s.get("promo_adjustment", 0), 2),
            "true_gp": round(s.get("true_profit", s["total_profit"]), 2),
            "total_bills": s.get("total_bills", 0), "total_pieces": s.get("total_pieces", 0),
            "sales_achievement_pct": round((s["total_sales"] / sales_t * 100) if sales_t else 0, 1),
            "gp_achievement_pct": round((s["total_profit"] / gp_t * 100) if gp_t else 0, 1),
            "achievement_pct": round(ach, 1),
            "eligible": bool(inc.get("eligible")),
            "slab_desc": (inc.get("slab_applied") or {}).get("description") or "",
            "components": {
                "gold": round(float(inc.get("gold_incentive") or 0), 2),
                "diamond": round(diamond, 2), "precious": round(precious, 2), "uncut": round(uncut, 2),
                "other_gp": round(diamond + precious + uncut, 2),
                "bills": round(float(inc.get("bills_incentive") or 0), 2),
                "pieces": round(float(inc.get("pieces_incentive") or 0), 2),
            },
            "gross": round(gross, 2),
            "direct": round(direct, 2),
            "store_pool": round(float(inc.get("store_pool_contribution") or 0), 2),
            "ho_pool": round(float(inc.get("ho_pool_contribution") or 0), 2),
            "special_duty_days": sd_days, "special_duty_aed": sd_aed,
            "total_payout": round(direct + sd_aed, 2),
            "split": split,
        })

    # pt.596 — mistake / not-confirmed fines come off the direct incentive; what it cannot cover carries to next month (same as the app)
    from routes.mistake_fines import fine_balances
    fb = await fine_balances(f"{year:04d}-{month:02d}", {str(x["employee_id"]): x["direct"] for x in slips if x["employee_id"]}, {str(x["employee_id"]) for x in slips if x["employee_id"]})
    for x in slips:
        b = fb.get(str(x["employee_id"] or ""))
        x["fines"] = {k: b[k] for k in ("fines", "carried_in", "due", "deducted", "carried_out")} if b else None
        if b:
            x["total_payout"] = round(x["direct"] - b["deducted"] + x["special_duty_aed"], 2)
    slips.sort(key=lambda e: (e["branch"], -e["gross"], e["name"] or ""))
    return slips, split


def _slip_styles():
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("st_t", parent=base["Title"], fontSize=18,
                                 textColor=colors.HexColor("#C04365"), alignment=0, spaceAfter=2),
        "sub": ParagraphStyle("st_s", parent=base["Normal"], fontSize=9.5,
                              textColor=colors.HexColor("#6B7280"), spaceAfter=6),
        "sec": ParagraphStyle("st_se", parent=base["Heading2"], fontSize=11.5,
                              textColor=colors.HexColor("#111827"), spaceBefore=10, spaceAfter=4),
        "small": ParagraphStyle("st_sm", parent=base["Normal"], fontSize=8.5,
                                textColor=colors.HexColor("#6B7280")),
    }


def _slip_flowables(slip: dict, st) -> list:
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Table, TableStyle, Paragraph, Spacer

    BRAND = colors.HexColor("#C04365")
    BRAND_LIGHT = colors.HexColor("#FFF0F5")
    GRID = colors.HexColor("#E5E7EB")
    sp = slip["split"]

    def money(v):
        return f"AED {float(v or 0):,.2f}"

    def tbl(rows, widths, header=True, highlight_last=False):
        t = Table(rows, colWidths=[w * mm for w in widths], hAlign="LEFT")
        styles = [
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.25, GRID),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ]
        if header:
            styles += [("BACKGROUND", (0, 0), (-1, 0), BRAND), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                       ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("ALIGN", (0, 0), (-1, 0), "LEFT")]
        if highlight_last:
            styles += [("BACKGROUND", (0, -1), (-1, -1), BRAND_LIGHT),
                       ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]
        t.setStyle(TableStyle(styles))
        return t

    story = [
        Paragraph("Nishka Jewellery — Incentive Slip", st["title"]),
        Paragraph(f"{slip['period_label']} · Confidential — personal incentive statement · "
                  f"Generated {datetime.now().strftime('%d/%m/%Y')}", st["sub"]),
    ]

    # Employee identity block
    ident = [
        ["Employee", (slip["name"] or "-"), "ID", (slip["employee_id"] or "-")],
        ["Branch", (slip["branch"] or "-"), "Designation", (slip["designation"] or "-")],
    ]
    it = Table(ident, colWidths=[24 * mm, 66 * mm, 26 * mm, 50 * mm], hAlign="LEFT")
    it.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.25, GRID),
        ("BACKGROUND", (0, 0), (0, -1), BRAND_LIGHT), ("BACKGROUND", (2, 0), (2, -1), BRAND_LIGHT),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [it, Spacer(1, 8)]

    # Target vs achievement
    metric_label = "Sales" if slip["target_metric"] == "sales" else ("GP" if slip["target_metric"] == "gp" else "—")
    story.append(Paragraph("Target &amp; Achievement", st["sec"]))
    ach_rows = [
        ["Metric", "Target", "Actual", "Achievement"],
        [f"{metric_label} target",
         money(slip["target_amount"]),
         money(slip["total_sales"] if slip["target_metric"] == "sales" else slip["total_gp"]),
         f"{slip['achievement_pct']:.0f}%"],
        ["Sales / GP", money(slip["total_sales"]), money(slip["total_gp"]),
         f"GP {slip['gp_achievement_pct']:.0f}%"],
    ]
    story += [tbl(ach_rows, [42, 40, 40, 34]), Spacer(1, 8)]

    # Promotion add-back — transparency for zero-making corporate offers.
    if slip.get("promo_adjustment", 0) > 0:
        story += [Paragraph(
            f"Promotion add-back: AED {slip['promo_adjustment']:,.2f} of making/stone cost from company "
            f"zero-making offers was excluded from your GP, so your incentive is not reduced by promotional "
            f"discounts (your true GP was AED {slip.get('true_gp', slip['total_gp']):,.2f}).", st["small"]),
            Spacer(1, 6)]

    # Component breakdown (detailed)
    story.append(Paragraph("Incentive Breakdown", st["sec"]))
    c = slip["components"]
    comp_rows = [
        ["Component", "Amount"],
        ["Gold", money(c["gold"])],
        ["Diamond / Precious / Uncut (GP)", money(c["other_gp"])],
        ["Bills", money(c["bills"])],
        ["Pieces", money(c["pieces"])],
        ["GROSS INCENTIVE", money(slip["gross"])],
    ]
    story += [tbl(comp_rows, [110, 46], highlight_last=True), Spacer(1, 8)]

    # The split — highlight the take-home
    story.append(Paragraph("Your Take-Home", st["sec"]))
    fn = slip.get("fines") or {}
    take_rows = [
        ["Item", "Amount"],
        [f"Direct incentive ({sp['split_direct_pct']:.0f}% of gross)", money(slip["direct"])],
        [f"Special duty ({slip['special_duty_days']} day(s))", money(slip["special_duty_aed"])],
    ]
    if fn:   # pt.596 — fines off the incentive, the rest carried to next month
        take_rows.append([f"Less: fines (this month {money(fn['fines'])}" + (f" + carried in {money(fn['carried_in'])}" if fn.get("carried_in") else "") + ")", "- " + money(fn["deducted"])])
    take_rows.append(["YOU TAKE HOME", money(slip["total_payout"])])
    story += [tbl(take_rows, [110, 46], highlight_last=True)]
    if fn:
        story += [Spacer(1, 4), Paragraph(
            f"Fines for mistakes / tickets not confirmed: due {money(fn['due'])}, taken from this month's incentive {money(fn['deducted'])}"
            + (f", <b>carried to next month {money(fn['carried_out'])}</b>." if fn.get("carried_out") else "."), st["small"])]
    story += [Spacer(1, 4), Paragraph(
        f"For transparency: of your gross incentive, {sp['split_store_pool_pct']:.0f}% "
        f"({money(slip['store_pool'])}) goes to your store support pool and "
        f"{sp['split_ho_pool_pct']:.0f}% ({money(slip['ho_pool'])}) to the Head-Office pool.",
        st["small"])]
    if not slip["eligible"]:
        story += [Spacer(1, 4), Paragraph(
            "Not eligible for incentive this month (below the minimum achievement floor).", st["small"])]
    story += [Spacer(1, 8), Paragraph(
        "This statement is personal and confidential. Automated document — please do not reply.",
        st["small"])]
    return story


def _build_slip_pdf(slip: dict) -> bytes:
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title="Incentive Slip", author="Nishka One")
    doc.build(_slip_flowables(slip, _slip_styles()))
    return buf.getvalue()


def _build_bulk_slips_pdf(slips: List[dict]) -> bytes:
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, PageBreak
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title="Incentive Slips", author="Nishka One")
    st = _slip_styles()
    story: list = []
    for i, slip in enumerate(slips):
        story += _slip_flowables(slip, st)
        if i < len(slips) - 1:
            story.append(PageBreak())
    doc.build(story)
    return buf.getvalue()


@router.get("/incentive-slip/{employee_id}")
async def incentive_slip(employee_id: str, year: int = Query(...),
                         month: int = Query(..., ge=1, le=12),
                         requester_id: str = Query(...), format: str = Query("pdf")):
    """A single employee's private incentive slip. Employees may pull their OWN
    slip; management (HR / executive) may pull anyone's."""
    req = await db.users.find_one({"employee_id": str(requester_id)})
    if not req:
        raise HTTPException(404, "Requester not found")
    is_self = str(requester_id) == str(employee_id)
    is_mgmt = req.get("role") in SLIP_SELF_OR_MGMT or req.get("is_admin")
    if not (is_self or is_mgmt):
        raise HTTPException(403, "You can only view your own incentive slip.")
    slips, _split = await _compute_slips(year, month, only_employee_id=employee_id)
    if not slips:
        raise HTTPException(404, f"No incentive record for {datetime(year, month, 1).strftime('%B %Y')}.")
    slip = slips[0]
    if (format or "pdf").lower() == "json":
        return slip
    pdf = await asyncio.to_thread(_build_slip_pdf, slip)
    fname = f"incentive_slip_{employee_id}_{year}-{month:02d}.pdf"
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.get("/incentive-slips")
async def incentive_slips_bulk(year: int = Query(...), month: int = Query(..., ge=1, le=12),
                               requester_id: str = Query(...), branch: Optional[str] = None,
                               format: str = Query("pdf")):
    """Bulk per-staff incentive slips (one page each) for HR / executives —
    optionally scoped to one branch."""
    req = await db.users.find_one({"employee_id": str(requester_id)})
    if not req:
        raise HTTPException(404, "Requester not found")
    if req.get("role") not in PAYOUT_ROLES and not req.get("is_admin"):
        raise HTTPException(403, "Access denied. Executive / HR role required.")
    slips, _split = await _compute_slips(year, month, branch=branch)
    if not slips:
        raise HTTPException(404, "No incentive records for this period.")
    if (format or "pdf").lower() == "json":
        return {"count": len(slips), "period_label": slips[0]["period_label"], "employees": slips}
    pdf = await asyncio.to_thread(_build_bulk_slips_pdf, slips)
    tag = (normalize_branch(branch) or "all") if branch else "all"
    fname = f"incentive_slips_{tag}_{year}-{month:02d}.pdf".replace(" ", "_")
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/incentive-slips/email-all")
async def email_all_slips(
    requester_id: str = Query(...),
    payload: Dict = Body(...),
):
    """Month-end one-tap dispatcher: email EACH salesperson their OWN private
    incentive slip (single-page PDF) to their address on file. Skips staff with
    no email. In preview (Safety Mode) sends are suppressed but the eligible
    count is reported so the flow can be validated end-to-end."""
    req = await db.users.find_one({"employee_id": str(requester_id)})
    if not req:
        raise HTTPException(404, "Requester not found")
    if req.get("role") not in PAYOUT_ROLES and not req.get("is_admin"):
        raise HTTPException(403, "Access denied. Executive / HR role required.")

    year = int(payload.get("year"))
    month = int(payload.get("month"))
    branch = (payload.get("branch") or "").strip() or None

    slips, _split = await _compute_slips(year, month, branch=branch)
    if not slips:
        raise HTTPException(404, "No incentive records for this period.")

    # Employee → email (prefer work → personal → generic `email`).
    email_by_id: Dict[str, str] = {}
    async for u in db.users.find(
        {}, {"_id": 0, "employee_id": 1, "email": 1, "work_email": 1, "personal_email": 1}
    ):
        eid = str(u.get("employee_id") or "")
        em = (u.get("work_email") or u.get("email") or u.get("personal_email") or "").strip()
        if eid and "@" in em:
            email_by_id[eid] = em

    from routes.email_service import send_email_with_attachments

    sent = 0
    skipped_no_email = 0
    failed = 0
    suppressed = False
    failures: List[str] = []
    for slip in slips:
        eid = str(slip.get("employee_id") or "")
        em = email_by_id.get(eid)
        if not em:
            skipped_no_email += 1
            continue
        pdf = await asyncio.to_thread(_build_slip_pdf, slip)
        comp = slip.get("components", {})
        html = (
            f"<div style='font-family:Arial,sans-serif;color:#1A1A1A'>"
            f"<h2 style='color:#C04365;margin:0 0 6px'>Your Incentive Slip — {slip['period_label']}</h2>"
            f"<p style='margin:0 0 10px;color:#555'>Hi {slip.get('name','')}, here is your private incentive statement "
            f"for <b>{slip['period_label']}</b>. This shows ONLY your own figures.</p>"
            f"<table style='border-collapse:collapse;font-size:14px'>"
            f"<tr><td style='padding:4px 12px'>Achievement</td><td style='padding:4px 12px;font-weight:700'>{slip.get('achievement_pct',0):.0f}%</td></tr>"
            f"<tr><td style='padding:4px 12px'>Gross incentive</td><td style='padding:4px 12px;font-weight:700'>AED {slip.get('gross',0):,.2f}</td></tr>"
            f"<tr><td style='padding:4px 12px'><b>Your take-home (direct)</b></td><td style='padding:4px 12px;font-weight:800;color:#065F46'>AED {slip.get('total_payout',0):,.2f}</td></tr>"
            f"</table>"
            f"<p style='margin:12px 0 0;color:#777;font-size:12px'>Your one-page slip is attached (PDF). "
            f"Automated message — please do not reply.</p></div>"
        )
        fname = f"incentive_slip_{eid}_{year}-{month:02d}.pdf"
        result = await send_email_with_attachments(
            to_emails=[em],
            subject=f"Your Nishka Incentive Slip — {slip['period_label']}",
            html_body=html,
            attachments=[(fname, pdf, "application/pdf")],
        )
        if result.get("suppressed"):
            suppressed = True
            sent += 1
        elif result.get("success"):
            sent += 1
        else:
            failed += 1
            if len(failures) < 10:
                failures.append(f"{slip.get('name','')} ({eid}): {result.get('error') or 'send failed'}")

    msg = (
        f"Preview (Safety Mode): {sent} slip email(s) prepared but NOT sent. Sends for real on production. "
        if suppressed else
        f"Sent {sent} incentive slip(s)."
    )
    if skipped_no_email:
        msg += f" {skipped_no_email} skipped (no email on file)."
    if failed:
        msg += f" {failed} failed."
    return {
        "success": failed == 0,
        "suppressed": suppressed,
        "total_slips": len(slips),
        "sent": sent,
        "skipped_no_email": skipped_no_email,
        "failed": failed,
        "failures": failures,
        "period_label": slips[0]["period_label"],
        "message": msg,
    }
