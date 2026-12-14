"""
Sales Dashboard API — shared core (constants, low-level helpers, router).

Split out of the former single ~9.8k-line routes/sales_dashboard.py (v213.117).
`core` owns the shared APIRouter, all module-level constants and the
cross-cutting helper functions. The domain submodules (targets, dashboard,
purity_pivot, velocity, periodicity, incentive, exports) attach their
endpoints to this same router. Behaviour is byte-for-byte identical to the
pre-split module.
"""
import csv
import re
import uuid
import asyncio
import logging
import io
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from io import StringIO
from typing import Optional, List, Dict

from fastapi import APIRouter, HTTPException, Query, UploadFile, File, Form, Body
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment

from database import db
from helpers.resp_cache import memo  # pt.571
from helpers.data_hygiene import JUNK_TARGET_NAMES
from helpers.gp_expr import SAFE_GP_EXPR, GUARDED_RAW_GP_EXPR, build_incentive_gp_expr
from helpers.branch_attribution import build_branch_override_map, branch_attr_stages, build_excluded_seller_names, home_branch_stages_from_match, build_alias_name_map

router = APIRouter(prefix="/api/sales-dashboard", tags=["Sales Dashboard"])
logger = logging.getLogger(__name__)

SALES_COL = "sales_invoices"
TARGETS_COL = "branch_sales_targets"
EMP_TARGETS_COL = "employee_sales_targets"
INCENTIVE_COL = "incentive_settings"
VISIBILITY_COL = "sales_visibility_settings"

# ⚠️ Excel "Profit" column is unreliable for Gold (some rows have profit values
# 100s× the net amount due to bad Excel formulas). Always recompute Gold GP from
# `(collected_making − making_cost) + (stone_collected − stone_cost)` on the fly.
# Diamond/Studded keep the raw profit column (more reliable for those types).
# GP expression — single source of truth, see helpers/gp_expr.py

DEFAULT_TARGET_SLABS = [
    {"min_achievement": 0, "max_achievement": 59.99, "gold_per_gm": 15, "diamond_pct": 0.50, "precious_pct": 0.50, "uncut_pct": 0.50, "bills_per_bill": 0},
    {"min_achievement": 60, "max_achievement": 79.99, "gold_per_gm": 25, "diamond_pct": 0.75, "precious_pct": 0.75, "uncut_pct": 0.75, "bills_per_bill": 0},
    {"min_achievement": 80, "max_achievement": 99.99, "gold_per_gm": 40, "diamond_pct": 1.00, "precious_pct": 1.00, "uncut_pct": 1.00, "bills_per_bill": 0},
    {"min_achievement": 100, "max_achievement": None, "gold_per_gm": 50, "diamond_pct": 1.25, "precious_pct": 1.25, "uncut_pct": 1.25, "bills_per_bill": 0},
]


# pt.302 — roles that manage / administer, never sell (any role containing "director" too).
MANAGEMENT_ROLES = {"director", "zonal_director", "chairman", "coo", "md", "hr", "superadmin"}
# pt.302 — designations that are NOT selling roles even when the department is RETAIL SALES
# (Store Director, cashier / back-office …). Word-bounded so "IT" / "HR" never match inside another word.
# pt.646 (owner: "All Guest Relations staff get targets") — Guest Relations is no longer in this list: Guest Relations
# staff posted in a store carry a target like sales staff, whatever their department says.
GUEST_RELATIONS_RE = re.compile(r"\b(GUEST\s*RELATIONS?\w*|GRE)\b")
_NON_SELLING_DESIG_RE = re.compile(
    r"\b(DIRECTOR|RECEPTION\w*|CASHIER|ACCOUNTS?\w*|FINANCE|HR|HUMAN\s*RESOURCES?"
    r"|IT|BARCOD\w*|SECURITY|DRIVER|HOUSEKEEP\w*|OFFICE\s*BOY|STORE\s*KEEPER|PURCHASE\w*|PROCUREMENT)\b"
)


def non_selling_designation(desig: str) -> Optional[str]:
    """The matched non-selling keyword in a designation (e.g. 'CASHIER'), else None."""
    m = _NON_SELLING_DESIG_RE.search((desig or "").upper())
    return m.group(1) if m else None


def _is_sales_target_eligible(u: Dict) -> bool:
    """Whether an employee should carry an individual sales target.

    v213.94 (per user) — eligibility is driven by **Department OR Section**
    containing "SALES" (e.g. Department="RETAIL SALES", Section="Sales"),
    with Designation kept as a fallback signal. Store Directors never carry a
    target (they manage, they don't sell), and Head-Office staff (IT,
    Barcoding, Marketing…) are excluded since they're not in a store.

    pt.302 (per user) — directors of ANY role (director / zonal_director / …)
    and non-selling designations (cashier, back-office …) are OFF the roster
    unless "Always include in Sales Targets" is on (HR in Employees, or the store's
    manager from Set Targets — pt.646). Guest Relations staff in a store are ON
    the roster by themselves (pt.646). HR can
    also tick "Exclude from Sales Targets" for someone whose title says SALES
    but who doesn't sell. Exclude wins over include.
    """
    role = (u.get("role") or "").lower()
    desig = (u.get("designation") or "").upper()
    # Resigned / deactivated staff never carry a target (hides them from the
    # performance-review grid and the unassigned-salespeople list).
    if u.get("is_active") is False:
        return False
    if u.get("exclude_from_targets") is True:
        return False
    # v213.148 — HR self-serve override. "Always include in targets" forces an
    # employee onto the Set-Targets / performance / unassigned grids regardless
    # of the job-title heuristic below, so HR can hand-pick sellers the rules
    # mis-classify (the inverse of the Jocelyn/Yakoob exclusion) without code
    # changes. Resigned/deactivated staff are still excluded (checked above).
    if u.get("always_include_in_targets") is True:
        return True
    if role in MANAGEMENT_ROLES or "director" in role or "DIRECTOR" in desig:
        return False
    if non_selling_designation(desig):
        return False
    branch = (u.get("branch") or u.get("branch_id") or "").upper()
    if branch in {"HO", "HEAD OFFICE", "HEADOFFICE"}:
        return False
    dept = (u.get("department") or "").upper()
    section = (u.get("section") or "").upper()
    return ("SALES" in dept) or ("SALES" in section) or ("SALES" in desig) or bool(GUEST_RELATIONS_RE.search(desig))


def roster_override_reason(u: Dict) -> Optional[str]:
    """pt.279 — why the 'Always include in Sales Targets' override is the ONLY reason this
    person sits on a Set-Targets roster. None when the base rule already makes them a seller
    (or the override is off), so genuine sellers HR hand-picked never trigger the warning."""
    if u.get("always_include_in_targets") is not True or u.get("is_active") is False:
        return None
    if _is_sales_target_eligible({**u, "always_include_in_targets": False}):
        return None
    role = (u.get("role") or "").lower()
    desig = (u.get("designation") or "").upper()
    dept = (u.get("department") or "").upper()
    what = desig or dept or "no sales role"
    if role in MANAGEMENT_ROLES or "director" in role or "DIRECTOR" in desig:
        return f"Store Director / management ({what or role}) — directors don't carry a target"
    _ns = non_selling_designation(desig)
    if _ns:
        return f"Not a selling role ({what}) — {_ns.title()} staff don't carry a target"
    branch = (u.get("branch") or u.get("branch_id") or "").upper()
    if branch in {"HO", "HEAD OFFICE", "HEADOFFICE"}:
        return f"Head-Office staff ({what}) — not posted in a store"
    return f"Not a sales role ({what}) — no SALES in department / section / designation"




async def get_incentive_slabs():
    """Get active incentive slab configuration (slabs only)."""
    setting = await db[INCENTIVE_COL].find_one({}, {"_id": 0})
    if setting and setting.get("target_slabs"):
        return setting["target_slabs"]
    return DEFAULT_TARGET_SLABS


async def get_incentive_setting():
    """Get the FULL active incentive setting doc — includes top-level
    policy fields (eligibility threshold, common-pool split, special-duty
    AED/day, scheme % etc.) that calc_incentive needs for the new 08/05/2026
    structure."""
    setting = await db[INCENTIVE_COL].find_one({}, {"_id": 0})
    if not setting:
        return {"target_slabs": DEFAULT_TARGET_SLABS}
    return setting


def calc_incentive(achievement_pct, sales_data, slabs_or_setting):
    """Calculate incentive based on achievement % and slab rates.

    Accepts either a list of slabs (legacy) or a full setting dict that
    carries the new 08/05/2026 policy fields (min_eligibility_pct,
    common_pool_pct, pool_store_pct, pool_ho_pct). When the setting dict
    is supplied, the new gold_gp_rate / other_gp_rate / pieces_aed math is
    applied. Otherwise we fall back to the legacy gold-per-gm + per-
    category-% formula so older callers keep working.
    """
    # Accept either a raw slab list or a full setting dict.
    if isinstance(slabs_or_setting, dict) and "target_slabs" in slabs_or_setting:
        setting = slabs_or_setting
        slabs = setting.get("target_slabs") or []
    else:
        setting = {}
        slabs = slabs_or_setting or []
    if not slabs:
        slabs = [{
            "min_achievement": 0, "max_achievement": None,
            "gold_fills_per_gm": 0, "diamond_pct": 0, "precious_pct": 0,
            "uncut_pct": 0, "bills_incentive_per_bill": 0,
        }]

    # Eligibility floor — below this, no incentive is paid (08/05/2026 policy).
    min_elig = setting.get("min_eligibility_pct")
    pool_pct_for_floor = setting.get("common_pool_pct") or 0
    if min_elig is not None and achievement_pct < min_elig:
        return {
            "slab_applied": {
                "min_achievement": 0,
                "max_achievement": min_elig,
                "gold_per_gm": 0,
                "gold_fills_per_gm": 0,
                "description": "Not eligible (<{}% GP)".format(min_elig),
            },
            "eligible": False,
            "min_eligibility_pct": min_elig,
            "gold_incentive": 0.0,
            "gold_incentive_gp_part": 0.0,
            "gold_incentive_weight_part": 0.0,
            "diamond_incentive": 0.0,
            "precious_incentive": 0.0,
            "uncut_incentive": 0.0,
            "bills_incentive": 0.0,
            "pieces_incentive": 0.0,
            "gross_incentive": 0.0,
            "direct_to_staff": 0.0,
            "common_pool_contribution": 0.0,
            "common_pool_pct": pool_pct_for_floor,
            "store_pool_contribution": 0.0,
            "store_pool_pct": setting.get("split_store_pool_pct") or 0,
            "ho_pool_contribution": 0.0,
            "ho_pool_pct": setting.get("split_ho_pool_pct") or 0,
            "total_incentive": 0.0,
        }

    matched_slab = slabs[0]
    for slab in slabs:
        mn = slab.get("min_achievement", 0)
        mx = slab.get("max_achievement")
        if mx is None:
            if achievement_pct >= mn:
                matched_slab = slab
                break
        elif mn <= achievement_pct < mx:
            # Max is EXCLUSIVE so contiguous policy bands (30-50, 50-75, 75-100,
            # 100+) route a boundary value to the HIGHER slab — e.g. exactly
            # 100% lands in the "100% and above" top slab, and 50% in the 50-75
            # band (per the 22/06/2026 Gold-and-Others policy).
            matched_slab = slab
            break

    # Slab-driven rates — new policy fields take precedence when set.
    gold_per_gm = matched_slab.get("gold_per_gm", matched_slab.get("gold_fills_per_gm", 0)) or 0
    diamond_pct = matched_slab.get("diamond_pct", 0) or 0
    precious_pct = matched_slab.get("precious_pct", 0) or 0
    uncut_pct = matched_slab.get("uncut_pct", 0) or 0
    bills_per_bill = matched_slab.get("bills_per_bill", matched_slab.get("bills_incentive_per_bill", 0)) or 0
    # New policy fields
    gold_gp_rate = matched_slab.get("gold_gp_rate", 0) or 0       # % of gold GP
    other_gp_rate = matched_slab.get("other_gp_rate", 0) or 0     # % across non-gold GP
    pieces_aed = matched_slab.get("pieces_aed", 0) or 0           # AED per piece

    # Sales-side inputs.
    gold_wt = sales_data.get("gold_gjw_wt", 0) or 0
    gold_gp_val = sales_data.get("gold_gp", 0) or 0
    diamond_making = sales_data.get("diamond_making", 0) or 0
    precious_making = sales_data.get("precious_making", 0) or 0
    uncut_making = sales_data.get("uncut_making", 0) or 0
    diamond_gp_val = sales_data.get("diamond_gp", diamond_making) or 0
    precious_gp_val = sales_data.get("precious_gp", precious_making) or 0
    uncut_gp_val = sales_data.get("uncut_gp", uncut_making) or 0
    total_bills = sales_data.get("total_bills", 0) or 0
    total_pieces = sales_data.get("total_pieces", 0) or 0

    # === Gold incentive ===
    # The 08/05/2026 policy combines two streams: a % of gold GP (gold_gp_rate)
    # AND a fixed AED-per-gram weight component (gold_per_gm). Either can be
    # zero — legacy settings only use the per-gram component.
    gold_incentive_gp = (gold_gp_val * gold_gp_rate / 100.0) if gold_gp_rate else 0.0
    gold_incentive_wt = gold_wt * gold_per_gm
    gold_incentive = gold_incentive_gp + gold_incentive_wt

    # === Non-gold (diamond/precious/uncut) ===
    # New policy: a SINGLE other_gp_rate applied across diamond+precious+uncut
    # GP. Legacy: separate per-category percentages on the making charge.
    if other_gp_rate:
        other_gp_total = diamond_gp_val + precious_gp_val + uncut_gp_val
        other_incentive = other_gp_total * other_gp_rate / 100.0
        # Allocate proportionally so the breakdown stays informative.
        denom = other_gp_total or 1.0
        diamond_incentive = other_incentive * (diamond_gp_val / denom)
        precious_incentive = other_incentive * (precious_gp_val / denom)
        uncut_incentive = other_incentive * (uncut_gp_val / denom)
    else:
        diamond_incentive = diamond_making * (diamond_pct / 100.0)
        precious_incentive = precious_making * (precious_pct / 100.0)
        uncut_incentive = uncut_making * (uncut_pct / 100.0)

    bills_incentive = total_bills * bills_per_bill
    pieces_incentive = total_pieces * pieces_aed

    # === Gross & pool split ===
    # Floor each component & the gross at 0 so negative GP / returns don't
    # render confusing 'negative incentive' chips on the salesperson tile.
    gold_incentive = max(0.0, gold_incentive)
    diamond_incentive = max(0.0, diamond_incentive)
    precious_incentive = max(0.0, precious_incentive)
    uncut_incentive = max(0.0, uncut_incentive)
    bills_incentive = max(0.0, bills_incentive)
    pieces_incentive = max(0.0, pieces_incentive)
    gross = gold_incentive + diamond_incentive + precious_incentive + uncut_incentive + bills_incentive + pieces_incentive

    # ---- Pool split (v213.237, 27/06/2026 policy) -------------------------
    # Of each salesperson's GROSS incentive:
    #   • direct (remainder)      → paid to the salesperson (their app)
    #   • split_store_pool_pct    → that store's support pool (mgr/cashier/GRE)
    #   • split_ho_pool_pct       → company-wide Head-Office pool
    # All %s are of GROSS and configurable on the active setting. When the new
    # fields are absent we fall back to the legacy single common_pool_pct model.
    store_pct = setting.get("split_store_pool_pct")
    ho_pct = setting.get("split_ho_pool_pct")
    if store_pct is None and ho_pct is None:
        legacy_pool = setting.get("common_pool_pct")
        legacy_pool = 0 if legacy_pool is None else max(0.0, min(100.0, float(legacy_pool)))
        store_pct, ho_pct = legacy_pool, 0.0
    store_pct = max(0.0, min(100.0, float(store_pct or 0)))
    ho_pct = max(0.0, min(100.0, float(ho_pct or 0)))
    pool_pct = min(100.0, store_pct + ho_pct)
    store_pool_contribution = gross * store_pct / 100.0
    ho_pool_contribution = gross * ho_pct / 100.0
    pool_contribution = store_pool_contribution + ho_pool_contribution
    direct_to_staff = gross - pool_contribution

    return {
        "slab_applied": matched_slab,
        "eligible": True,
        "min_eligibility_pct": min_elig,
        "gold_incentive": round(gold_incentive, 2),
        "gold_incentive_gp_part": round(gold_incentive_gp, 2),
        "gold_incentive_weight_part": round(gold_incentive_wt, 2),
        "diamond_incentive": round(diamond_incentive, 2),
        "precious_incentive": round(precious_incentive, 2),
        "uncut_incentive": round(uncut_incentive, 2),
        "bills_incentive": round(bills_incentive, 2),
        "pieces_incentive": round(pieces_incentive, 2),
        "gross_incentive": round(gross, 2),
        "direct_to_staff": round(direct_to_staff, 2),
        "common_pool_contribution": round(pool_contribution, 2),
        "common_pool_pct": pool_pct,
        "store_pool_contribution": round(store_pool_contribution, 2),
        "store_pool_pct": store_pct,
        "ho_pool_contribution": round(ho_pool_contribution, 2),
        "ho_pool_pct": ho_pct,
        # total_incentive kept for backwards compatibility with existing UI —
        # under the new policy it represents the DIRECT payout (after pool).
        "total_incentive": round(direct_to_staff if pool_pct > 0 else gross, 2),
    }


# ============ DASHBOARD API ============



MANAGEMENT_ROLES = {"superadmin", "coo", "chairman", "md", "hr", "hod"}
# Top leadership — ALWAYS see every active branch; a per-user portal-branch
# scope must never narrow them (that scope is for branch-specific accountants).
LEADERSHIP_ROLES = {"superadmin", "coo", "chairman", "md"}
# Roles that see their assigned branches
DIRECTOR_ROLES = {"director", "cluster_director", "zonal_director"}
# HO branch identifier
HO_BRANCH = "HEAD OFFICE"



DEFAULT_VISIBILITY = {
    "employee":  {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": False, "branch_sales": False, "all_branches": False},
    "manager":   {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": False},
    "director":  {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": False},
    "coo":       {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
    "hr":        {"own_sales": False, "own_target": False, "own_incentive": False, "own_ranking": False, "team_sales": True, "branch_sales": True, "all_branches": True},
    "md":        {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
    "chairman":  {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
    "superadmin": {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
}




ARTICLE_LABELS = {
    "GJW": "Gold Jewellery",
    "GCGB": "Gold Coins & Bars",
    "DJW": "Diamond Jewellery",
    "PRJW": "Precious Stone",
    "UDJW": "Uncut Diamond",
    "PTJW": "Platinum Jewellery",
    "SJW": "Silver Jewellery",
    "SCSB": "Silver Coins & Bars",
    "OTHER": "Other"
}
GOLD_WEIGHT_TYPES = {"GJW", "GCGB"}
STUDDED_TYPES = {"DJW", "PRJW", "UDJW", "PTJW"}
# pt.252 — silver: GP = source Profit column (net − total cost, like diamond), grams
# reported separately from gold, paid through the diamond/other bucket.
SILVER_TYPES = {"SJW", "SCSB"}

# pt.126.9 — SINGLE SOURCE OF TRUTH for detecting a gold coin/bar by product
# name. In the ERP many coins/bars arrive with a blank/GJW Article code
# (product names like 'INGOT', '24 KARAT 99.9', 'GOLD COIN', 'GIFT COIN',
# 'GOLD BAR'), so their sale weight would fall under GOLD JEWELLERY. This
# pattern reclassifies them to GCGB at INGEST (see excel_upload.extract_sales_row)
# so coins/bars are logged as GCGB everywhere across the app — not just patched
# in the Stock-Turn Value-Turn aggregation (which imports the string form).
GOLD_COINBAR_REGEX_STR = r"COIN|INGOT|BULLION|BISCUIT|TOLA|\bBAR\b|99\.9|\b999\b|KILO|MINT"
_GOLD_COINBAR_RE = re.compile(GOLD_COINBAR_REGEX_STR)


def normalize_gold_article_type(article_type, product_name) -> str:
    """Reclassify a GOLD sales row to GCGB when its product name is a coin/bar.
    Rows already tagged GCGB stay GCGB; non-gold rows (DJW/PRJW/UDJW/PTJW/OTHER)
    are returned unchanged. Case-insensitive on the product name. This is the
    canonical rule used by the ingest pipeline and the backfill endpoint."""
    at = (article_type or "").strip().upper()
    if at == "GCGB":
        return "GCGB"
    if at != "GJW":
        return at
    if _GOLD_COINBAR_RE.search((product_name or "").upper()):
        return "GCGB"
    return at

# v212.0 (16/05/2026): Gold Making Discount thresholds — user-approved.
# These tier the % of making waived from the price tag at the till.
#   < GREEN   → healthy margin, no flag
#   < AMBER   → watch
#   ≥ AMBER   → alert (banner on dashboard, red chip on PDF cover)
GOLD_MAKING_DISCOUNT_GREEN = 30.0
GOLD_MAKING_DISCOUNT_AMBER = 50.0




def _build_gold_making_discount(making_amount: float,
                                 collected_making: float,
                                 by_article_rows: list,
                                 by_branch_rows: list) -> dict:
    """Produce the Gold Making Discount payload — combined + GJW vs GCGB
    + per-branch + threshold tier. Returns an honest "available: False"
    flag when `making_amount` is zero across the entire period (old data
    ingested before v212.0 lacks the gross column so we can't compute
    the discount — show a friendly empty state instead of a fake 100%).
    """

    def _tier(pct: float) -> str:
        if pct is None:
            return "unknown"
        if pct < GOLD_MAKING_DISCOUNT_GREEN:
            return "green"
        if pct < GOLD_MAKING_DISCOUNT_AMBER:
            return "amber"
        return "red"

    def _row(ma: float, cm: float, mc: float = 0.0, net: float = 0.0) -> dict:
        ma = round(ma or 0, 2)
        cm = round(cm or 0, 2)
        mc = round(mc or 0, 2)
        net = round(net or 0, 2)
        discount = round(ma - cm, 2)
        pct = round((discount / ma) * 100, 1) if ma > 0 else None
        # v213.82 — Making % = Making Profit / Net Sales × 100
        # (mirrors the "Making %" column shown in the mobile app's
        # Gross Profit Breakdown modal).
        making_profit = round(cm - mc, 2)
        making_pct = round((making_profit / net) * 100, 1) if net > 0 else None
        return {
            "making_amount": ma,
            "collected_making": cm,
            "making_cost": mc,
            "net_amount": net,
            "making_profit": making_profit,
            "making_pct": making_pct,
            "discount_aed": discount,
            "discount_pct": pct,
            "tier": _tier(pct),
        }

    by_article = {}
    for r in by_article_rows or []:
        code = r.get("_id")
        if code in ("GJW", "GCGB"):
            by_article[code] = _row(
                r.get("making_amount"), r.get("collected_making"),
                r.get("making_cost"), r.get("net_amount"),
            )

    # Aggregate per-branch (rows arrive as branch+article pairs — we sum to branch level)
    branch_acc: dict = {}
    for r in by_branch_rows or []:
        key = (r.get("_id") or {}).get("branch")
        if not key:
            continue
        b = branch_acc.setdefault(key, {"making_amount": 0.0, "collected_making": 0.0,
                                         "making_cost": 0.0, "net_amount": 0.0,
                                         "gjw": {"making_amount": 0.0, "collected_making": 0.0,
                                                  "making_cost": 0.0, "net_amount": 0.0},
                                         "gcgb": {"making_amount": 0.0, "collected_making": 0.0,
                                                   "making_cost": 0.0, "net_amount": 0.0}})
        ma = float(r.get("making_amount") or 0)
        cm = float(r.get("collected_making") or 0)
        mc = float(r.get("making_cost") or 0)
        net = float(r.get("net_amount") or 0)
        b["making_amount"] += ma
        b["collected_making"] += cm
        b["making_cost"] += mc
        b["net_amount"] += net
        art = (r.get("_id") or {}).get("article_type", "").upper()
        if art == "GJW":
            b["gjw"]["making_amount"] += ma
            b["gjw"]["collected_making"] += cm
            b["gjw"]["making_cost"] += mc
            b["gjw"]["net_amount"] += net
        elif art == "GCGB":
            b["gcgb"]["making_amount"] += ma
            b["gcgb"]["collected_making"] += cm
            b["gcgb"]["making_cost"] += mc
            b["gcgb"]["net_amount"] += net
    by_branch = []
    for branch_name, acc in branch_acc.items():
        item = _row(acc["making_amount"], acc["collected_making"],
                     acc["making_cost"], acc["net_amount"])
        item["branch"] = branch_name
        item["gjw"]  = _row(acc["gjw"]["making_amount"], acc["gjw"]["collected_making"],
                             acc["gjw"]["making_cost"], acc["gjw"]["net_amount"])
        item["gcgb"] = _row(acc["gcgb"]["making_amount"], acc["gcgb"]["collected_making"],
                             acc["gcgb"]["making_cost"], acc["gcgb"]["net_amount"])
        by_branch.append(item)
    # Sort branches by discount % desc (laggard first — directors see the worst offender)
    by_branch.sort(key=lambda x: (x.get("discount_pct") or 0), reverse=True)

    # v213.82 — Sum making_cost + net_amount across all branches so the
    # Combined row's Making % is consistent with the per-branch rows.
    total_making_cost = sum((acc.get("making_cost") or 0) for acc in branch_acc.values())
    total_net_amount  = sum((acc.get("net_amount")  or 0) for acc in branch_acc.values())
    combined = _row(making_amount, collected_making,
                     total_making_cost, total_net_amount)
    return {
        # When no rows in the period carried `making_amount`, the metric is
        # not computable. Tell the client honestly instead of showing "0%".
        "available": (making_amount or 0) > 0,
        "thresholds": {"green": GOLD_MAKING_DISCOUNT_GREEN, "amber": GOLD_MAKING_DISCOUNT_AMBER},
        "combined": combined,
        "by_article": by_article,   # {"GJW": {...}, "GCGB": {...}}
        "by_branch": by_branch,     # list sorted by discount % desc
    }


def _build_studded_discount(by_branch_rows: list) -> dict:
    """pt.294 — Studded (Diamond / Polki / Uncut / Platinum) discount payload:
    combined + per-article + per-branch. Discount % = Discount / Net Sales.
    Diamond Disc % = (Diamond charge − collected) / Diamond charge (DJW).
    MC Disc % = Discount / Collected making (PRJW / UDJW)."""

    def _acc():
        return {"net_amount": 0.0, "discount": 0.0, "profit": 0.0, "collected_making": 0.0,
                "diamond_charge": 0.0, "diamond_charge_collected": 0.0, "mc_discount": 0.0, "mc_collected": 0.0}

    def _add(acc: dict, r: dict, art: str):
        acc["net_amount"] += float(r.get("net_amount") or 0)
        acc["discount"] += float(r.get("discount") or 0)
        acc["profit"] += float(r.get("profit") or 0)
        acc["collected_making"] += float(r.get("collected_making") or 0)
        if art == "DJW":
            acc["diamond_charge"] += float(r.get("diamond_charge") or 0)
            acc["diamond_charge_collected"] += float(r.get("diamond_charge_collected") or 0)
        elif art in ("PRJW", "UDJW"):
            acc["mc_discount"] += float(r.get("discount") or 0)
            acc["mc_collected"] += float(r.get("collected_making") or 0)

    def _row(acc: dict) -> dict:
        net, disc = round(acc["net_amount"], 2), round(acc["discount"], 2)
        dc, dcc = acc["diamond_charge"], acc["diamond_charge_collected"]
        return {
            "net_amount": net,
            "discount_aed": disc,
            "discount_pct": round(disc / net * 100, 1) if net > 0 else None,
            "gp_pct": round(acc["profit"] / net * 100, 1) if net > 0 else None,
            "diamond_charge": round(dc, 2),
            "diamond_discount_aed": round(dc - dcc, 2) if dc > 0 else 0.0,
            "diamond_disc_pct": round((dc - dcc) / dc * 100, 1) if dc > 0 else None,
            "mc_disc_pct": round(acc["mc_discount"] / acc["mc_collected"] * 100, 1) if acc["mc_collected"] > 0 else None,
        }

    branch_acc: dict = {}
    article_acc: dict = {}
    total = _acc()
    for r in by_branch_rows or []:
        key = (r.get("_id") or {})
        br, art = key.get("branch"), (key.get("article_type") or "").upper()
        if not br:
            continue
        _add(branch_acc.setdefault(br, _acc()), r, art)
        _add(article_acc.setdefault(art, _acc()), r, art)
        _add(total, r, art)
    by_branch = []
    for br, acc in branch_acc.items():
        item = _row(acc)
        item["branch"] = br
        by_branch.append(item)
    by_branch.sort(key=lambda x: (x.get("discount_pct") or 0), reverse=True)
    by_article = {ARTICLE_LABELS.get(a, a): _row(acc) for a, acc in article_acc.items() if acc["net_amount"] > 0}
    return {"available": total["net_amount"] > 0, "combined": _row(total), "by_article": by_article, "by_branch": by_branch}



# Canonical branch names — all variants map to these


BRANCH_CANONICAL_MAP = {
    "AL BARSHA": "BARSHA",
    "AL KARAMA": "KARAMA",
    "MUSSAFAH": "MUSAFFAH",
    "MUSSAFFAH": "MUSAFFAH",
    "AL MUSAFFAH": "MUSAFFAH",
    "AL MUSSAFAH": "MUSAFFAH",
    "AL MUSSAFFAH": "MUSAFFAH",
    "AL HAMDAN": "HAMDAN",
    "SAFARI MALL-SHARJAH": "SAFARI MALL",
    "SAFARI MALL SHARJAH": "SAFARI MALL",
    "SAFARI": "SAFARI MALL",
    "HEAD OFFICE": "HO",
    "HEADOFFICE": "HO",   # pt.451 — legacy Data-Upload spelling; never a second store
    "HEAD-OFFICE": "HO",
    # pt.228 — Silver store: the JewelStep export spells it "SILVER - MUSAFFAH"
    # (spaces, double-F); the existing inactive branch master is "SILVER-MUSSAFAH"
    # (double-S). Unify every spelling to the master so all wiring stays intact.
    "SILVER - MUSAFFAH": "SILVER-MUSSAFAH",
    "SILVER-MUSAFFAH": "SILVER-MUSSAFAH",
    "SILVER MUSAFFAH": "SILVER-MUSSAFAH",
    "SILVER - MUSSAFAH": "SILVER-MUSSAFAH",
    "SILVER MUSSAFAH": "SILVER-MUSSAFAH",
}

def normalize_branch(name: str) -> str:
    """Convert any branch variant to its canonical name.

    pt.213 — Dynamic Branches: resolution order is (1) the hardcoded
    BRANCH_CANONICAL_MAP — ALWAYS wins, so existing attribution never changes;
    (2) admin-supplied aliases learned from the branch master; (3) an alnum-key
    match against any ACTIVE branch (auto-handles spacing/punctuation spellings
    of a newly-added store, e.g. 'AL QUSAIS' / 'Al-Qusais' → 'AL QUSAIS'); then
    (4) identity. Everything past (1) is purely additive, so adding a store in
    Branch Management needs zero code changes."""
    upper = (name or "").strip().upper()
    if not upper:
        return upper
    if upper in BRANCH_CANONICAL_MAP:
        return BRANCH_CANONICAL_MAP[upper]
    learned = _DYN_BRANCH_ALIASES.get("learned", {})
    if upper in learned:
        return learned[upper]
    alnum = "".join(ch for ch in upper if ch.isalnum())
    alnum_map = _DYN_BRANCH_ALIASES.get("alnum", {})
    if alnum and alnum in alnum_map:
        return alnum_map[alnum]
    return upper


# pt.213 — Dynamic branch alias maps, populated from the branch master (masters
# collection) + a `branch_aliases` learned store. Refreshed on startup and after
# any Branch-Management write. normalize_branch() is sync + hot, so it reads
# these prebuilt dicts (never the DB). The hardcoded BRANCH_CANONICAL_MAP always
# takes precedence, so a stale/empty cache can only fail to canonicalise a
# brand-new spelling — never regress an existing one.
_DYN_BRANCH_ALIASES: dict = {"learned": {}, "alnum": {}}


async def refresh_branch_aliases() -> dict:
    """Rebuild the dynamic branch-alias maps from the masters collection and the
    `branch_aliases` learned store. Returns the counts (handy for verification)."""
    learned: dict = {}
    alnum: dict = {}
    async for m in db["masters"].find(
        {"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}
    ):
        meta = m.get("metadata") or {}
        if meta.get("is_active") is False:
            continue  # inactive branches shouldn't capture stray spellings
        canonical = (m.get("value") or "").strip().upper()
        if not canonical:
            continue
        # alnum-key of the canonical name → canonical (spacing/punct variants).
        ak = "".join(ch for ch in canonical if ch.isalnum())
        if ak:
            alnum.setdefault(ak, canonical)
        # branch_id + admin-supplied aliases → canonical (arbitrary spellings).
        legacy = (meta.get("branch_id") or "").strip().upper()
        if legacy and legacy != canonical:
            learned.setdefault(legacy, canonical)
        for a in (meta.get("aliases") or []):
            au = str(a or "").strip().upper()
            if au and au != canonical:
                learned.setdefault(au, canonical)
    # Learned spellings persisted by the Excel auto-learner.
    async for r in db["branch_aliases"].find({}, {"_id": 0, "alias": 1, "canonical": 1}):
        au = str(r.get("alias") or "").strip().upper()
        cv = str(r.get("canonical") or "").strip().upper()
        if au and cv and au not in BRANCH_CANONICAL_MAP:
            learned.setdefault(au, cv)
    _DYN_BRANCH_ALIASES["learned"] = learned
    _DYN_BRANCH_ALIASES["alnum"] = alnum
    return {"learned": len(learned), "alnum": len(alnum)}


async def learn_branch_alias(raw: str) -> Optional[str]:
    """pt.213 — Excel auto-learn: if `raw` is an unknown branch spelling whose
    alnum-key matches exactly one ACTIVE branch, persist alias→canonical so the
    exact spelling canonicalises everywhere from now on. Returns the canonical it
    was mapped to, else None. Safe: only ever maps to an existing active branch."""
    upper = (raw or "").strip().upper()
    if not upper or upper in BRANCH_CANONICAL_MAP:
        return None
    if upper in _DYN_BRANCH_ALIASES.get("learned", {}):
        return _DYN_BRANCH_ALIASES["learned"][upper]
    ak = "".join(ch for ch in upper if ch.isalnum())
    canonical = _DYN_BRANCH_ALIASES.get("alnum", {}).get(ak)
    if not canonical or canonical == upper:
        return None
    await db["branch_aliases"].update_one(
        {"alias": upper},
        {"$set": {"alias": upper, "canonical": canonical,
                  "learned_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )
    _DYN_BRANCH_ALIASES["learned"][upper] = canonical
    return canonical

def get_all_variants(canonical: str) -> list:
    """Given a canonical branch name, return all DB variants that map to it —
    the hardcoded map PLUS (pt.451) the Branch-Management aliases / branch code
    and the spacing-free form, so a store added in Branch Management (AL QUOZ,
    alias QUOZ) matches its records exactly like a legacy store does."""
    variants = {canonical}
    for variant, canon in BRANCH_CANONICAL_MAP.items():
        if canon == canonical:
            variants.add(variant)
    for variant, canon in (_DYN_BRANCH_ALIASES.get("learned") or {}).items():
        if canon == canonical:
            variants.add(variant)
    ak = "".join(ch for ch in (canonical or "").upper() if ch.isalnum())
    if ak and (_DYN_BRANCH_ALIASES.get("alnum") or {}).get(ak) == canonical:
        variants.add(ak)
    return list(variants)


def active_canonical_branches() -> list:
    """pt.451 — every ACTIVE store name (hardcoded canonicals ∪ Branch Management), for code that
    must enumerate stores (file-name detection, pickers) without a DB round-trip."""
    out = set(BRANCH_CANONICAL_MAP.values())
    out |= set((_DYN_BRANCH_ALIASES.get("alnum") or {}).values())
    return sorted(x for x in out if x)


# v213.70 — Inactive-branch suppression. Branches admin marks a branch
# inactive when it's closed / discontinued; from that moment the branch's
# historical invoices must stop polluting Top-Branch, Top-Earner and
# Compare-Branches aggregations (it's a business-rule "soft delete").
# Result is cached for 60 seconds so the master collection isn't hit on
# every dashboard request.
import time as _t
_INACTIVE_CACHE: dict = {"expires": 0.0, "values": set()}


async def get_inactive_branch_aliases() -> set:
    """Return every alias spelling for branches whose master record is
    explicitly inactive. The cache is keyed on wall-clock seconds — short
    TTL keeps the dashboard responsive while still picking up
    Branches-admin toggles within ~1 minute."""
    now = _t.time()
    if _INACTIVE_CACHE["expires"] > now:
        return _INACTIVE_CACHE["values"]

    inactive = set()
    cursor = db["masters"].find(
        {"master_type": "branch", "metadata.is_active": False},
        {"_id": 0, "value": 1, "metadata": 1},
    )
    async for m in cursor:
        canonical = (m.get("value") or "").strip().upper()
        legacy = ((m.get("metadata") or {}).get("branch_id") or "").strip().upper()
        if canonical:
            inactive.add(canonical)
            inactive.update(get_all_variants(canonical))
        if legacy:
            inactive.add(legacy)
    _INACTIVE_CACHE["values"] = inactive
    _INACTIVE_CACHE["expires"] = now + 60.0
    return inactive




# ---------------------------------------------------------------------------
# v213.159 — SHARED salesperson aggregation.
# /performance (Set-Targets) and /targets/performance-review used to aggregate
# salespeople with SUBTLY different rules (sales_amount vs net_amount, directee
# vs branch scoping, blocked-name exclusion, bill counting). That made the GP
# achievement & sales differ between the two screens. They now BOTH call this
# helper, so their Sales / GP / branch / bills / salesperson-universe / scoping
# are guaranteed identical. Set-Targets is the source of truth, so this is a
# verbatim extraction of get_performance_dashboard's aggregation block.
# ---------------------------------------------------------------------------
async def aggregate_month_history(year: int, month: int, months_back: int = 3, only_sales_persons: Optional[List[str]] = None):
    """Lightweight per-salesperson net-bills + net-GP% history for the last
    `months_back` months (incl. the given month) — powers the 3-month sparkline
    on the Performance Review. ONE aggregation over the whole window (grouped by
    salesperson + YYYY-MM), using the SAME incentive-GP expression and net-bill
    (distinct sale − distinct return) logic as the main grid, then bucketed to
    canonical employee names via the shared alias resolver. Unscoped: a person's
    totals match the grid's per-person totals regardless of branch.
    Returns (history_map{NAME_UP: [{year, month, bills, gp_pct}, ... oldest→newest]}, ym_list)."""
    from helpers.incentive_exempt import get_exempt_barcodes, get_zero_making_threshold, get_returned_barcodes
    from helpers.salesperson_match import resolve_salesperson_codes

    ym_list = []
    y, m = year, month
    for _ in range(max(1, months_back)):
        ym_list.append((y, m))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    ym_list.reverse()  # oldest → newest
    from_y, from_m = ym_list[0]
    from_date = f"{from_y:04d}-{from_m:02d}-01"
    to_date = f"{year:04d}-{month:02d}-31"  # string upper-bound, safe for YYYY-MM-DD

    _exempt_bc = await get_exempt_barcodes()
    _zm = await get_zero_making_threshold()
    _ret_bc = await get_returned_barcodes(from_date, to_date)
    _inc_gp = build_incentive_gp_expr(_exempt_bc, _zm, _ret_bc)

    # pt.230 — the per-(sp, month, invoice) roll-up (needed for the NET bill
    # count) groups on high-cardinality invoice_no, which is the slow part
    # (~18s over 3 months on this Atlas tier). Split it PER MONTH and run the
    # months CONCURRENTLY (asyncio.gather) — identical rows, ~18s → ~8s. Each
    # month keeps the optional one-person scope.
    #
    # NET bill definition (2026-06 policy): a bill counts if it has a SALE line
    # AND a POSITIVE net (a partial return that leaves items on the bill still
    # counts; only a FULLY-returned bill, net<=0, is dropped). Matches the POS
    # "bills sold" count. gp/net are summed per invoice then re-summed.
    _grp_stage = {"$group": {
        "_id": {"sp": "$sales_person", "ym": {"$substr": ["$date", 0, 7]}, "inv": "$invoice_no"},
        "inv_net": {"$sum": {"$ifNull": ["$net_amount", 0]}},
        "has_sale": {"$max": {"$cond": [{"$eq": ["$is_return", True]}, 0, 1]}},
        "has_ret": {"$max": {"$cond": [{"$eq": ["$is_return", True]}, 1, 0]}},
        "gp": {"$sum": _inc_gp},
        "net": {"$sum": "$net_amount"},
    }}

    async def _hist_one_month(_y, _m):
        _mp = [{"$match": {"date": {"$gte": f"{_y:04d}-{_m:02d}-01", "$lte": f"{_y:04d}-{_m:02d}-31"}}}]
        if only_sales_persons is not None:
            _mp.append({"$match": {"sales_person": {"$in": only_sales_persons}}})
        _mp.append(_grp_stage)
        return await db[SALES_COL].aggregate(_mp, allowDiskUse=True).to_list(None)

    _month_results = await asyncio.gather(*[_hist_one_month(_y, _m) for (_y, _m) in ym_list])
    rows = [r for _sub in _month_results for r in _sub]

    _distinct_sp = list({(r["_id"]["sp"] or "").strip() for r in rows if (r["_id"]["sp"] or "").strip()})
    _resolved = await resolve_salesperson_codes(db, _distinct_sp)
    alias_to_name = {}
    for _sn, _info in _resolved.items():
        _cn = (_info.get("name") or "").strip().upper()
        if _cn:
            alias_to_name[" ".join(_sn.upper().split())] = _cn

    # Merge per (canonical person, month), keeping a per-invoice net so aliased
    # spellings on the SAME invoice are netted together (counted once).
    acc: Dict[str, Dict[str, dict]] = {}
    for r in rows:
        sp = (r["_id"]["sp"] or "").strip()
        if not sp:
            continue
        key = alias_to_name.get(" ".join(sp.upper().split())) or sp.upper()
        ymk = r["_id"]["ym"]
        inv = r["_id"]["inv"]
        cell = acc.setdefault(key, {}).setdefault(ymk, {"invs": {}, "gp": 0.0, "net": 0.0})
        cell["gp"] += r.get("gp") or 0.0
        cell["net"] += r.get("net") or 0.0
        if inv:
            iv = cell["invs"].setdefault(inv, {"net": 0.0, "has_sale": 0, "has_ret": 0})
            iv["net"] += float(r.get("inv_net") or 0)
            iv["has_sale"] = max(iv["has_sale"], int(r.get("has_sale") or 0))
            iv["has_ret"] = max(iv["has_ret"], int(r.get("has_ret") or 0))

    out: Dict[str, list] = {}
    for key, months_map in acc.items():
        hist = []
        for (yy, mm) in ym_list:
            c = months_map.get(f"{yy:04d}-{mm:02d}")
            if c:
                bills = sum(1 for iv in c["invs"].values() if iv["has_sale"] and iv["net"] > 0.001)
                returns = sum(1 for iv in c["invs"].values() if iv["has_ret"])
                gp_pct = round(c["gp"] / c["net"] * 100, 2) if c["net"] else 0.0
            else:
                bills, returns, gp_pct = 0, 0, 0.0
            hist.append({"year": yy, "month": mm, "bills": bills, "returns": returns, "gp_pct": gp_pct})
        out[key] = hist
    return out, ym_list



@memo("sales", 120)   # pt.571 — the same month roll-up feeds Performance, Payout, Upload checklist and Set-Targets at once
async def aggregate_salespeople_performance(
    year: int,
    month: int,
    employee_id: Optional[str] = None,
    branch: Optional[str] = None,
    employee_name: Optional[str] = None,
    with_store_cards: bool = False,
):
    """Return (sp_map, blocked_names) for the month.

    sp_map[UPPER name] = {sales_person, branch, total_sales (sales_amount),
      total_net (net_amount), total_profit (SAFE_GP_EXPR), total_gross_wt,
      total_bills, gold_gjw_wt, diamond_making, precious_making, uncut_making,
      categories{article_type: {bills, gross_wt, sales_amount, collected_making,
      profit}}}.
    blocked_names = UPPERCASE names that are NOT target-eligible (HO / directors /
      non-sales / deactivated) — already excluded from sp_map.

    Roster (v213.160): the grid lists EVERY active sales-eligible employee — even
    with ZERO sales this month — so targets can be set before they start selling.

    Branch attribution (v213.162 — user-approved "count GP at the store where the
    bill was rung"): an employee WITH sales is displayed (and grouped) under their
    PRIMARY INVOICE BRANCH — the store where they actually rang most of their
    bills — so the per-branch GP totals on Performance Review / Set-Targets reconcile
    exactly with the Set-Targets store card (`/branch-targets/comprehensive`, which
    sums GP by the invoice branch). ZERO-sales roster staff (no invoices yet) keep
    their HR posting branch (users.branch_id) so an Employee-Management move still
    surfaces them under their new store for target-setting. Each entry also carries
    `hr_branch` (the HR posting branch) and `branch_mismatch` (True when a seller's
    invoice branch differs from their HR branch) so the UI can flag people selling
    away from their posted store. Scope (pt.487): directees (name) ∪ allowed
    branches (by the RESOLVED display branch). Global roles see all.
    """
    import calendar
    from helpers.branch_scope import (
        get_user_allowed_branches,
        get_directee_names,
        normalize_branch as _nbr,
    )

    from_date = f"{year}-{month:02d}-01"
    last_day = calendar.monthrange(year, month)[1]
    to_date = f"{year}-{month:02d}-{last_day}"

    allowed_branches: Optional[set] = None
    if employee_id:
        allowed = await get_user_allowed_branches(db, employee_id)
        if allowed is not None:
            allowed_branches = set(allowed)

    # pt.303 — directee precedence (Option A) is a STORE-DIRECTOR scope only. A
    # global viewer (COO / Chairman / MD / HR / SuperAdmin → allowed None) who
    # happens to be the Reporting-Hierarchy director of a few HO people must
    # still see the whole roster — otherwise 007's Performance Review collapsed
    # to his 4 directees and every other target showed as "unmatched".
    directees: set = set()
    if employee_id and allowed_branches is not None:
        directees = await get_directee_names(db, employee_id)

    # Branches an admin switched OFF (Branch Management → Active toggle,
    # metadata.is_active=False) drop out of the Targets/Performance grid AND
    # their store card entirely. Reversible — flip the branch back to Active.
    _inactive_norm = {_nbr(b) for b in await get_inactive_branch_aliases()}

    # ---- Phase 1: aggregate ALL sales by salesperson (NO scoping yet) ----
    # v213.168 — do NOT pre-filter by the invoice `branch`: a salesperson's sales
    # are attributed to their Employee-Management (home) branch, so all of their
    # bills (incl. ones rung at another till) must aggregate. Branch scoping is
    # applied in Phase 3 on the resolved HOME branch.
    match_filter: dict = {"date": {"$gte": from_date, "$lte": to_date}}
    if employee_name:
        match_filter["sales_person"] = employee_name.upper()

    # v213.243 — salesman-incentive GP treats making_cost/stone_cost as 0 for
    # zero-making EXEMPT barcodes. Empty list -> identical to SAFE_GP_EXPR.
    from helpers.incentive_exempt import get_exempt_barcodes, incentive_gp_expr
    _exempt_bc = await get_exempt_barcodes()
    _inc_gp_expr = await incentive_gp_expr(from_date, to_date)

    _group = {
        "_id": {"sp": "$sales_person", "branch": "$branch", "cat": "$article_type"},
        "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
        # v213.247 — track DISTINCT return invoices too so the person-level
        # bill count can be reported NET (sale bills − return bills) per the
        # 2026-06 user request (e.g. SUTHEESH KUMAR 38 sale − 1 return = 37).
        "return_invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$invoice_no", "$$REMOVE"]}},
        "gross_wt": {"$sum": "$gross_wt"},
        "net_wt": {"$sum": "$net_wt"},
        "pcs": {"$sum": {"$ifNull": ["$pcs", 0]}},
        "sales_amount": {"$sum": "$sales_amount"},
        "net_amount": {"$sum": "$net_amount"},
        "collected_making": {"$sum": "$collected_making"},
        "profit": {"$sum": _inc_gp_expr},
    }
    # Only compute the TRUE (un-exempted) GP alongside when there ARE exempt
    # barcodes, so the no-exemption hot path stays identical. The per-person
    # delta (adjusted - true) is surfaced as `promo_adjustment`.
    if _exempt_bc:
        _group["true_profit"] = {"$sum": SAFE_GP_EXPR}
    pipeline = [
        {"$match": match_filter},
        {"$group": _group},
        # pt.571 — only the COUNT of distinct invoices is used, so the invoice lists stay in the database (they were most of the bytes)
        {"$addFields": {"n_inv": {"$size": "$invoices"}}},
        {"$project": {"invoices": 0, "return_invoices": 0}},
    ]
    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)

    # v213.170 — apply Salesperson-Linking aliases: a linked POS sales spelling
    # (e.g. 'ABIN', 'SANNA  HUSSAIN') is re-bucketed under the employee's canonical
    # name so the grid shows ONE person, not a duplicate sales row + roster row.
    # v213.246 — resolve POS names to employees the SAME way the Incentive Audit
    # does (manual alias → exact name → safe token-subset auto-match) via the
    # shared resolver, so the Payout Sheet / Set-Targets / Performance Review
    # attribute every seller identically and the Payout↔Audit reconciliation
    # reads clean. (Was manual `salesperson_aliases` ONLY, so auto-matchable
    # spellings like 'NITHYALAKSHMI MUPPIDATHI' stayed unattributed.)
    from helpers.salesperson_match import resolve_salesperson_codes
    _distinct_sp = list({(r["_id"]["sp"] or "").strip() for r in rows if (r["_id"]["sp"] or "").strip()})
    _resolved_codes = await resolve_salesperson_codes(db, _distinct_sp)
    alias_to_name = {}
    for _sn, _info in _resolved_codes.items():
        _cn = (_info.get("name") or "").strip().upper()
        if _cn:
            alias_to_name[" ".join(_sn.upper().split())] = _cn

    # ---- NET bill count (2026-06 policy) ----------------------------------
    # "Bills sold" = distinct invoices with a SALE line AND a POSITIVE net.
    # A PARTIAL return (items still left on the bill → net>0) still counts as a
    # bill; only a FULLY-returned bill (net<=0) is dropped. Standalone credit
    # notes (return-only, no sale line) are neither counted nor subtracted.
    # This matches the POS "bills" count (was: sale invoices − EVERY return,
    # which wrongly dropped partial-return bills). Computed via a dedicated per-
    # (salesperson, branch, invoice) net roll-up, then merged to the canonical
    # person so aliased spellings on the same invoice net together.
    # pt.571 — the same per-invoice net roll-up now runs IN the database: each POS spelling is mapped to its canonical person
    # first (so aliased spellings on one invoice still net together), then invoices are counted per (person, branch) —
    # only the counts come back instead of one row per invoice.
    _raw_sp = sorted({r["_id"]["sp"] for r in rows if isinstance(r["_id"].get("sp"), str) and r["_id"]["sp"].strip()})
    _canon_sp = [alias_to_name.get(" ".join(x.strip().upper().split())) or x.strip().upper() for x in _raw_sp]
    _bill_pipeline = [
        {"$match": match_filter},
        {"$project": {
            "c": {"$let": {"vars": {"i": {"$indexOfArray": [{"$literal": _raw_sp}, "$sales_person"]}},
                           "in": {"$cond": [{"$lt": ["$$i", 0]}, "", {"$arrayElemAt": [{"$literal": _canon_sp}, "$$i"]}]}}},
            "b": {"$trim": {"input": {"$ifNull": ["$branch", ""]}}},
            "inv": "$invoice_no",
            "net": {"$ifNull": ["$net_amount", 0]},
            "ret": {"$eq": ["$is_return", True]},
        }},
        {"$match": {"c": {"$ne": ""}, "inv": {"$nin": [None, "", 0, False]}}},
        {"$group": {"_id": {"c": "$c", "b": "$b", "inv": "$inv"}, "net": {"$sum": "$net"},
                    "has_sale": {"$max": {"$cond": ["$ret", 0, 1]}}, "has_ret": {"$max": {"$cond": ["$ret", 1, 0]}}}},
        {"$group": {"_id": {"c": "$_id.c", "b": "$_id.b"},
                    "sale_bills": {"$sum": "$has_sale"},
                    "net_bills": {"$sum": {"$cond": [{"$and": [{"$eq": ["$has_sale", 1]}, {"$gt": ["$net", 0.001]}]}, 1, 0]}},
                    "full_return_bills": {"$sum": {"$cond": [{"$and": [{"$eq": ["$has_sale", 1]}, {"$lte": ["$net", 0.001]}]}, 1, 0]}},
                    "return_bills": {"$sum": "$has_ret"}}},
    ]
    _bill_by_nb: dict = {}   # (canonKey, branch) -> counts
    for _br in (await db[SALES_COL].aggregate(_bill_pipeline).to_list(None)) if _raw_sp else []:
        _bill_by_nb[(_br["_id"]["c"], _br["_id"]["b"])] = {k: int(_br.get(k) or 0) for k in ("net_bills", "sale_bills", "full_return_bills", "return_bills")}

    # v213.176 — build per-(salesperson, SALE-LOCATION branch) breakdown FIRST,
    # then derive per-person merged totals + a per-branch GP/sales split. The bill
    # is attributed to the till where it was rung (sale location), so every branch
    # total reconciles with the Sales Turnover module.
    def _empty(name):
        return {
            "sales_person": name,
            "total_sales": 0, "total_net": 0, "total_profit": 0,
            "total_true_profit": 0,
            "total_gross_wt": 0, "total_bills": 0, "total_pieces": 0,
            # v213.247 — net bills = sale_bills − return_bills. Surface the raw
            # counts too so directors can see who has high returns at a glance.
            # v213.x (2026-06) — total_bills is NET-of-FULL-returns only (partial
            # returns keep the bill); full_return_bills = bills fully returned.
            "sale_bills": 0, "return_bills": 0, "full_return_bills": 0,
            "gold_gjw_wt": 0, "diamond_making": 0,
            "precious_making": 0, "uncut_making": 0,
            # v213.245 — per-category GROSS PROFIT surfaced at the root so
            # calc_incentive() (which pays gold as a % of gold_gp under the
            # 08/05/2026 policy) receives the right profit fields. Mirrors the
            # Incentive Audit's per-salesperson roll-up (GJW+GCGB→gold_gp,
            # DJW+PTJW→diamond_gp, PRJW→precious_gp, UDJW→uncut_gp). Without
            # these the payout sheet computed a near-zero gold incentive.
            "gold_gp": 0, "diamond_gp": 0, "precious_gp": 0, "uncut_gp": 0,
            "categories": {},
        }

    def _add_metrics(dst, cat, r_bills, r):
        dst["total_sales"] += r["sales_amount"]
        dst["total_net"] += r["net_amount"]
        dst["total_profit"] += r["profit"]
        dst["total_true_profit"] += r.get("true_profit", r["profit"])
        dst["total_gross_wt"] += r["gross_wt"]
        dst["total_pieces"] += int(r.get("pcs") or 0)
        if cat in ("GJW", "GCGB"):
            dst["gold_gjw_wt"] += r["gross_wt"]
            dst["gold_gp"] += r["profit"]
        elif cat in SILVER_TYPES:
            # pt.252 — silver pays like diamond (Profit-column GP via other_gp_rate);
            # grams no longer inflate the gold per-gram component.
            dst["diamond_making"] += r["collected_making"]
            dst["diamond_gp"] += r["profit"]
            dst["silver_gp"] = dst.get("silver_gp", 0) + r["profit"]
            dst["silver_wt"] = dst.get("silver_wt", 0) + r["gross_wt"]
        elif cat == "DJW":
            dst["diamond_making"] += r["collected_making"]
            dst["diamond_gp"] += r["profit"]
        elif cat == "PTJW":
            dst["diamond_gp"] += r["profit"]
        elif cat == "PRJW":
            dst["precious_making"] += r["collected_making"]
            dst["precious_gp"] += r["profit"]
        elif cat == "UDJW":
            dst["uncut_making"] += r["collected_making"]
            dst["uncut_gp"] += r["profit"]

    def _add_cat(dst, cat, r_bills, r):
        _cat = dst["categories"].get(cat)
        if _cat:
            # Merge: same category can arrive from multiple aliased spellings of the
            # same person at the same branch — accumulate, never overwrite.
            _cat["bills"] += r_bills
            _cat["gross_wt"] = round(_cat["gross_wt"] + r["gross_wt"], 3)
            _cat["pcs"] = _cat.get("pcs", 0) + int(r.get("pcs") or 0)
            _cat["sales_amount"] = round(_cat["sales_amount"] + r["sales_amount"], 2)
            _cat["net_amount"] = round(_cat.get("net_amount", 0) + r["net_amount"], 2)
            _cat["collected_making"] = round(_cat["collected_making"] + r["collected_making"], 2)
            _cat["profit"] = round(_cat["profit"] + r["profit"], 2)
        else:
            dst["categories"][cat] = {
                "bills": r_bills,
                "gross_wt": round(r["gross_wt"], 3),
                "pcs": int(r.get("pcs") or 0),
                "sales_amount": round(r["sales_amount"], 2),
                "net_amount": round(r["net_amount"], 2),
                "collected_making": round(r["collected_making"], 2),
                "profit": round(r["profit"], 2),
            }

    raw_pb: dict = {}   # UPPER name -> {SALE branch -> breakdown}
    for r in rows:
        sp = (r["_id"]["sp"] or "").strip()
        if not sp:
            continue
        _canon = alias_to_name.get(" ".join(sp.upper().split()))
        key = _canon or sp.upper()
        br = (r["_id"]["branch"] or "").strip()
        cat = r["_id"]["cat"]
        bills = int(r.get("n_inv") or 0)
        per_b = raw_pb.setdefault(key, {})
        s = per_b.get(br)
        if s is None:
            s = _empty(_canon or sp)
            per_b[br] = s
        _add_metrics(s, cat, bills, r)
        _add_cat(s, cat, bills, r)

    # total_bills = NET-of-FULL-returns distinct invoices per (person, branch),
    # from the dedicated per-invoice net roll-up (_bill_by_nb) computed above.
    # An invoice spanning gold + diamond is ONE bill; a PARTIAL return keeps the
    # bill (net still >0); only a FULLY-returned bill is dropped. Matches POS.
    for _key, _pb in raw_pb.items():
        for _brn, _s in _pb.items():
            _s.pop("_inv", None)
            _s.pop("_ret", None)
            _b = _bill_by_nb.get((_key, _brn), {})
            _s["sale_bills"] = int(_b.get("sale_bills", 0))
            _s["return_bills"] = int(_b.get("return_bills", 0))
            _s["full_return_bills"] = int(_b.get("full_return_bills", 0))
            _s["total_bills"] = int(_b.get("net_bills", 0))

    # Per-person merged totals + per-branch GP/sales split (primary = highest GP;
    # ties broken by sales then branch name for determinism).
    raw: dict = {}
    per_branch_split: dict = {}   # key -> [{branch, gp, sales, bills}] desc by gp
    primary_sale_branch: dict = {}
    for key, per_b in raw_pb.items():
        name = next(iter(per_b.values()))["sales_person"]
        merged = _empty(name)
        split = []
        for br, s in per_b.items():
            for fld in ("total_sales", "total_net", "total_profit", "total_true_profit",
                        "total_gross_wt", "total_bills", "total_pieces", "sale_bills",
                        "return_bills", "full_return_bills", "gold_gjw_wt", "diamond_making",
                        "precious_making", "uncut_making",
                        "gold_gp", "diamond_gp", "precious_gp", "uncut_gp"):
                merged[fld] += s[fld]
            # pt.466 — silver grams/GP travel with the person so reports can keep them out of the gold weight
            for fld in ("silver_wt", "silver_gp"):
                if s.get(fld):
                    merged[fld] = merged.get(fld, 0) + s[fld]
            for cat, c in s["categories"].items():
                mc = merged["categories"].get(cat)
                if mc:
                    mc["bills"] += c["bills"]
                    mc["gross_wt"] = round(mc["gross_wt"] + c["gross_wt"], 3)
                    mc["pcs"] = mc.get("pcs", 0) + c.get("pcs", 0)
                    mc["sales_amount"] = round(mc["sales_amount"] + c["sales_amount"], 2)
                    mc["net_amount"] = round(mc.get("net_amount", 0) + c.get("net_amount", 0), 2)
                    mc["collected_making"] = round(mc["collected_making"] + c["collected_making"], 2)
                    mc["profit"] = round(mc["profit"] + c["profit"], 2)
                else:
                    merged["categories"][cat] = dict(c)
            split.append({
                "branch": br,
                "gp": round(s["total_profit"], 2),
                "sales": round(s["total_sales"], 2),
                "bills": s["total_bills"],
            })
        split.sort(key=lambda x: (x["gp"], x["sales"], x["branch"]), reverse=True)
        per_branch_split[key] = split
        primary_sale_branch[key] = split[0]["branch"] if split else ""
        raw[key] = merged

    # ---- Phase 2: employee roster from users ----
    eligible_branch: dict = {}   # UPPER name -> HR posting branch (users.branch_id)
    forced_reason: dict = {}     # pt.279 — UPPER name -> why only the 'always include' override put them here
    blocked_names: set = set()
    # pt.302 — a person a director deliberately gave a target THIS month stays on the
    # roster even if the job-title rule says "not a seller" (e.g. a Guest-Relations
    # trainee with a small GP target). Inactive / HR-excluded people are still out.
    _target_eids: set = set()
    try:
        async for _t in db[EMP_TARGETS_COL].find({"year": year, "month": month}, {"_id": 0, "employee_id": 1}):
            if _t.get("employee_id"):
                _target_eids.add(str(_t["employee_id"]).strip())
    except Exception:  # noqa: BLE001
        pass
    async for _u in db["users"].find(
        {}, {"_id": 0, "name": 1, "designation": 1, "department": 1,
             "section": 1, "branch": 1, "branch_id": 1, "role": 1, "is_active": 1,
             "always_include_in_targets": 1, "exclude_from_targets": 1, "employee_id": 1}
    ):
        _nm = (_u.get("name") or "").strip().upper()
        if not _nm:
            continue
        _has_target = str(_u.get("employee_id") or "").strip() in _target_eids
        if _is_sales_target_eligible(_u):
            eligible_branch[_nm] = (_u.get("branch_id") or _u.get("branch") or "")
            _why = roster_override_reason(_u)
            if _why:
                forced_reason[_nm] = {"employee_id": str(_u.get("employee_id") or ""), "reason": _why,
                                      "designation": _u.get("designation") or "", "department": _u.get("department") or ""}
        elif _has_target and _u.get("is_active") is not False and _u.get("exclude_from_targets") is not True:
            eligible_branch[_nm] = (_u.get("branch_id") or _u.get("branch") or "")
            _why = roster_override_reason({**_u, "always_include_in_targets": True}) or "not a selling role"
            forced_reason[_nm] = {"employee_id": str(_u.get("employee_id") or ""),
                                  "reason": f"Target set for this month although {_why[0].lower() + _why[1:]}",
                                  "designation": _u.get("designation") or "", "department": _u.get("department") or ""}
        else:
            blocked_names.add(_nm)

    # ---- Phase 2b: home-branch override map (current Employee-Management branch) ----
    # A salesperson ROW belongs to their CURRENT store: every salesperson (active OR
    # resigned -> last branch) and every Salesperson-Linking alias maps to their home
    # branch. After a transfer (e.g. HAMDAN -> BARSHA) the person's row moves to the
    # new store instantly; their pre-transfer sales still count toward the OLD store's
    # SHOWROOM GP (store_cards, by sale location).
    override_branch = await build_branch_override_map(db)

    # ---- Phase 3: build roster + apply scoping ----
    # Roster = active-eligible employees ∪ anyone with sales who isn't blocked.
    # v213.177 — the salesperson ROW sits under their current Employee-Management
    # (home) branch and carries their TOTAL GP + a `per_branch` sale-location split.
    # The branch SHOWROOM GP (store_cards) is computed by SALE LOCATION so it matches
    # the Sales Turnover module, independent of who is currently posted where.
    branch_norm = _nbr(branch) if branch else None
    sp_map: dict = {}
    store_cards: dict = {}
    names = set(eligible_branch) | set(raw)
    if employee_name:
        names = {n for n in names if n == employee_name.upper()}

    def _branch_in_view(b: str) -> bool:
        # Branch-level scope (store cards). NOT directee-filtered: a store owns the
        # GP of every bill rung at its till, including by visiting / transferred staff.
        if _nbr(b) in _inactive_norm:
            return False
        if branch_norm is not None and _nbr(b) != branch_norm:
            return False
        if allowed_branches is not None and _nbr(b) not in allowed_branches:
            return False
        return True

    # Showroom GP per branch = SALE-LOCATION (every non-blocked seller's per-branch
    # GP, scoped to the viewer's branches). Includes transferred-away staff's old
    # sales so a store's total still reconciles with Sales Turnover.
    if with_store_cards:
        for key, per_b in raw_pb.items():
            if key in blocked_names:
                continue
            for br, seg in per_b.items():
                if not _branch_in_view(br):
                    continue
                sc = store_cards.setdefault(br, {"gp": 0.0, "sales": 0.0, "bills": 0})
                sc["gp"] += seg["total_profit"]
                sc["sales"] += seg["total_sales"]
                sc["bills"] += seg["total_bills"]
        for br, sc in store_cards.items():
            sc["gp"] = round(sc["gp"], 2)
            sc["sales"] = round(sc["sales"], 2)

    def _default_scope(disp_branch: str, key: str) -> bool:
        # Per-person (grid) scope = people posted in ANY of the viewer's stores (assigned ∪ directed) PLUS anyone who
        # reports to them. pt.487: was "directees only" once a director had one directee — Sameer (043) is assigned
        # AL QUOZ + KARAMA + SAFARI MALL but KARAMA's staff report to 012, so KARAMA never showed for him.
        if _nbr(disp_branch) in _inactive_norm:
            return False
        if branch_norm is not None and _nbr(disp_branch) != branch_norm:
            return False
        if key in directees:
            return True
        if allowed_branches is not None and _nbr(disp_branch) not in allowed_branches:
            return False
        return True

    for key in names:
        if key in blocked_names:
            continue  # directors / HO / non-sales / deactivated — never on the grid
        is_elig = key in eligible_branch
        has_sales = key in raw
        if not is_elig and not has_sales:
            continue
        # Row sits under the person's CURRENT Employee-Management (home) branch;
        # sales-only names with no employee record fall back to their primary till.
        disp_branch = override_branch.get(key) or eligible_branch.get(key) or primary_sale_branch.get(key) or ""
        if not _default_scope(disp_branch, key):
            continue
        s = dict(raw[key]) if has_sales else _empty(key)
        s["branch"] = disp_branch
        s["hr_branch"] = eligible_branch.get(key, "") or disp_branch
        s["branch_mismatch"] = False
        s["per_branch"] = per_branch_split.get(key, [])
        s["roster_warning"] = forced_reason.get(key)
        # Promo add-back = adjusted incentive GP − true GP (making/stone cost
        # forgiven on zero-making EXEMPT barcodes). 0 when nothing is exempt.
        _true = s.get("total_true_profit", s["total_profit"])
        s["true_profit"] = round(_true, 2)
        s["promo_adjustment"] = round(s["total_profit"] - _true, 2)
        sp_map[key] = s

    if with_store_cards:
        return sp_map, blocked_names, store_cards
    return sp_map, blocked_names
