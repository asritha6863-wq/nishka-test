"""Zero-Making Incentive EXEMPT Barcodes + Promotion-Expense report.

When a store gives a customer a "zero making" (below-cost) promotional offer on
a specific piece, the making_cost / stone_cost on that barcode would create a
NEGATIVE gross profit that unfairly reduces the SALESMAN's incentive. Barcodes
added here are treated as making_cost = stone_cost = 0 in the salesman-incentive
GP ONLY (Payout Sheet, Incentive Slips, Performance Review, Set-Targets and the
employee's My-Performance tile). The true store GP on the Sales Dashboard is
unaffected.

The value the company absorbs (Σ making_cost + stone_cost across exempt lines)
is reported here as the "Promotion Expense", with per-branch, per-salesperson
and per-product detail. Barcodes are global / permanent until removed.

RBAC: module key ``incentive_exemptions`` — SuperAdmin / HR / Directors MANAGE;
COO / MD / Chairman / HOD may VIEW.
"""
from helpers.resp_cache import cached  # pt.571
from fastapi import APIRouter, HTTPException, Query, Body
from typing import Optional, Dict, List
from datetime import datetime, timezone
import calendar
import logging

from database import db
from helpers.incentive_exempt import (
    EXEMPT_COLLECTION, get_exempt_barcodes, bump_exempt_cache, _norm,
    get_zero_making_threshold, set_zero_making_threshold,
)
from helpers.permissions import verify_permission, is_full_access
from helpers.branch_scope import get_user_allowed_branches, normalize_branch
from helpers.gp_expr import GUARDED_RAW_GP_EXPR
from helpers.date_format import fmt_range

router = APIRouter(prefix="/api/incentive-exemptions", tags=["Incentive Exemptions"])
logger = logging.getLogger(__name__)

SALES_COL = "sales_invoices"
EXEMPT_LOG = "incentive_exempt_log"


async def _log_exempt_event(barcode: str, action: str, user: dict, employee_id: str,
                            note: str = "", extra: dict = None):
    """Append an immutable audit entry for an exemption ADD / REMOVE so the
    portal can show who changed what and when (survives a hard-delete of the
    barcode doc)."""
    entry = {
        "barcode": barcode,
        "action": action,  # "added" | "removed"
        "by": str(employee_id),
        "by_name": (user or {}).get("name") or "",
        "at": datetime.now(timezone.utc).isoformat(),
        "note": note or "",
    }
    if extra:
        entry.update(extra)
    try:
        await db[EXEMPT_LOG].insert_one(entry)
    except Exception:
        pass


def _bump_incentive_caches():
    """Invalidate the exempt-barcode cache AND the downstream incentive-view
    caches (Performance Review + Payout Sheet) so an exemption / threshold
    change is reflected on the very next load, not after the TTL."""
    bump_exempt_cache()
    try:
        from routes.sales_dashboard.targets import clear_performance_review_cache
        clear_performance_review_cache()
    except Exception:
        pass
    try:
        from routes.incentive_pool import clear_payout_cache
        clear_payout_cache()
    except Exception:
        pass


async def _verify(employee_id: str, action: str = "view"):
    u = await db.users.find_one({"employee_id": str(employee_id)})
    if not u:
        raise HTTPException(404, "User not found")
    role = (u.get("role") or "").lower()
    if is_full_access(str(employee_id), role) or u.get("is_admin"):
        return u
    if not await verify_permission(str(employee_id), "incentive_exemptions", action):
        raise HTTPException(403, "Access denied. You need the 'Incentive Exemptions' permission.")
    return u


@router.get("/barcodes")
async def list_barcodes(employee_id: str = Query(...)):
    """Every exempt barcode with its note + who added it (newest first)."""
    await _verify(employee_id, "view")
    rows = await db[EXEMPT_COLLECTION].find({}, {"_id": 0}).sort("created_at", -1).to_list(None)
    active = [r for r in rows if r.get("active", True)]
    return {"count": len(active), "barcodes": rows}


@router.post("/barcodes")
async def add_barcodes(employee_id: str = Query(...), payload: Dict = Body(...)):
    """Add one or many barcodes. Accepts `barcode` (single) or `barcodes`
    (list, or a comma / newline / semicolon separated string) + optional note."""
    u = await _verify(employee_id, "add")
    raw = payload.get("barcodes")
    if raw is None:
        raw = payload.get("barcode")
    if isinstance(raw, str):
        raw = [p for p in raw.replace(";", ",").replace("\n", ",").split(",")]
    codes = sorted({_norm(x) for x in (raw or []) if _norm(x)})
    if not codes:
        raise HTTPException(400, "Provide at least one barcode.")
    note = (payload.get("note") or "").strip()
    now = datetime.now(timezone.utc).isoformat()
    added: List[str] = []
    skipped: List[str] = []
    for code in codes:
        existing = await db[EXEMPT_COLLECTION].find_one({"barcode": code})
        if existing and existing.get("active", True):
            skipped.append(code)
            continue
        await db[EXEMPT_COLLECTION].update_one(
            {"barcode": code},
            {"$set": {"barcode": code, "note": note, "active": True,
                      "added_by": str(employee_id), "added_by_name": u.get("name") or "",
                      "created_at": now, "updated_at": now}},
            upsert=True,
        )
        added.append(code)
        await _log_exempt_event(code, "added", u, employee_id, note=note)
    _bump_incentive_caches()
    return {"success": True, "added": added, "skipped_already_present": skipped,
            "total_active": len(await get_exempt_barcodes(force=True))}


@router.delete("/barcodes/{barcode}")
async def remove_barcode(barcode: str, employee_id: str = Query(...)):
    """Remove a barcode from the exempt list (its GP is penalised again).
    Records a removal entry in the audit log first."""
    u = await _verify(employee_id, "delete")
    code = _norm(barcode)
    prior = await db[EXEMPT_COLLECTION].find_one({"barcode": code}, {"_id": 0})
    res = await db[EXEMPT_COLLECTION].delete_one({"barcode": code})
    if res.deleted_count == 0:
        raise HTTPException(404, f"Barcode {code} not found in the exempt list.")
    await _log_exempt_event(
        code, "removed", u, employee_id,
        note=(prior or {}).get("note") or "",
        extra={"originally_added_by_name": (prior or {}).get("added_by_name") or "",
               "originally_added_at": (prior or {}).get("created_at") or ""},
    )
    _bump_incentive_caches()
    return {"success": True, "removed": code}


@router.get("/log")
async def exemption_log(employee_id: str = Query(...), limit: int = Query(100)):
    """Recent exemption change history (add / remove) — newest first. Existing
    exempt barcodes (added before logging existed, or auto-detected) are surfaced
    as synthetic 'added' events from their stored added_by/created_at so the log
    is complete."""
    await _verify(employee_id, "view")
    rows = await db[EXEMPT_LOG].find({}, {"_id": 0}).sort("at", -1).to_list(None)
    logged_added = {r["barcode"] for r in rows if r.get("action") == "added"}
    # synthesise 'added' events for current barcodes not represented in the log
    current = await db[EXEMPT_COLLECTION].find({}, {"_id": 0}).to_list(None)
    for b in current:
        bc = b.get("barcode")
        if not bc or bc in logged_added:
            continue
        rows.append({
            "barcode": bc, "action": "added",
            "by": b.get("added_by") or "", "by_name": b.get("added_by_name") or "",
            "at": b.get("created_at") or "", "note": b.get("note") or "",
            "synthetic": True,
        })
    rows.sort(key=lambda r: r.get("at") or "", reverse=True)
    return {"count": len(rows), "log": rows[:max(1, min(limit, 500))]}


_PROMO_PROJ = {"_id": 0, "barcode": 1, "product": 1, "article_type": 1, "branch": 1,
               "sales_person": 1, "date": 1, "invoice_no": 1, "net_amount": 1,
               "making_cost": 1, "stone_cost": 1, "collected_making": 1,
               "making_amount": 1, "stone_collected": 1, "pcs": 1, "is_return": 1,
               "gross_wt": 1}


def _summarize(docs, branch_set, allowed_norm, with_disc=False):
    """Aggregate sales lines into totals / by-branch / by-salesperson / detail.
    Each line's promotion_expense = making_cost + stone_cost (the cost the
    company absorbed). When ``with_disc`` the derived making-discount % is added
    to each detail row (= (making_amount − collected_making) / making_amount)."""
    tot = {"lines": 0, "pieces": 0, "bills": 0, "making_cost": 0.0,
           "stone_cost": 0.0, "promotion_expense": 0.0, "net_amount": 0.0,
           "collected_making": 0.0, "gross_wt": 0.0}
    by_branch: Dict[str, dict] = {}
    by_sp: Dict[str, dict] = {}
    bills = set()
    detail: List[dict] = []
    for d in docs:
        b = normalize_branch(d.get("branch") or "") or (d.get("branch") or "")
        if branch_set and normalize_branch(b) not in branch_set:
            continue
        if allowed_norm is not None and normalize_branch(b) not in allowed_norm:
            continue
        mc = float(d.get("making_cost") or 0)
        sc = float(d.get("stone_cost") or 0)
        promo = round(mc + sc, 2)
        net = float(d.get("net_amount") or 0)
        cm = float(d.get("collected_making") or 0)
        ma = float(d.get("making_amount") or 0)
        pcs = int(d.get("pcs") or 0)
        gw = float(d.get("gross_wt") or 0)
        inv = d.get("invoice_no")
        sp = d.get("sales_person") or "—"
        tot["lines"] += 1
        tot["pieces"] += pcs
        tot["making_cost"] += mc
        tot["stone_cost"] += sc
        tot["promotion_expense"] += promo
        tot["net_amount"] += net
        tot["collected_making"] += cm
        tot["gross_wt"] += gw
        if inv and not d.get("is_return"):
            bills.add(inv)
        bb = by_branch.setdefault(b, {"branch": b, "lines": 0, "pieces": 0,
                                      "promotion_expense": 0.0, "net_amount": 0.0,
                                      "making_cost": 0.0, "stone_cost": 0.0, "gross_wt": 0.0})
        bb["lines"] += 1
        bb["pieces"] += pcs
        bb["promotion_expense"] += promo
        bb["net_amount"] += net
        bb["making_cost"] += mc
        bb["stone_cost"] += sc
        bb["gross_wt"] += gw
        ss = by_sp.setdefault(sp, {"sales_person": sp, "branch": b, "lines": 0,
                                   "pieces": 0, "promotion_expense": 0.0, "net_amount": 0.0,
                                   "making_cost": 0.0, "stone_cost": 0.0, "gross_wt": 0.0})
        ss["lines"] += 1
        ss["pieces"] += pcs
        ss["promotion_expense"] += promo
        ss["net_amount"] += net
        ss["making_cost"] += mc
        ss["stone_cost"] += sc
        ss["gross_wt"] += gw
        row = {
            "barcode": d.get("barcode"), "product": d.get("product") or "",
            "article_type": d.get("article_type") or "", "branch": b,
            "sales_person": sp, "date": d.get("date"), "invoice_no": inv,
            "net_amount": round(net, 2), "making_cost": round(mc, 2),
            "stone_cost": round(sc, 2), "collected_making": round(cm, 2),
            "stone_collected": round(float(d.get("stone_collected") or 0), 2),
            "pieces": pcs, "gross_wt": round(gw, 3), "promotion_expense": promo,
        }
        if with_disc:
            row["making_amount"] = round(ma, 2)
            row["making_discount_pct"] = round(((ma - cm) / ma * 100) if ma > 0 else 0.0, 1)
        detail.append(row)

    tot["bills"] = len(bills)
    for k in ("making_cost", "stone_cost", "promotion_expense", "net_amount", "collected_making"):
        tot[k] = round(tot[k], 2)
    tot["gross_wt"] = round(tot["gross_wt"], 3)
    for v in by_branch.values():
        v["promotion_expense"] = round(v["promotion_expense"], 2)
        v["net_amount"] = round(v["net_amount"], 2)
        v["making_cost"] = round(v["making_cost"], 2)
        v["stone_cost"] = round(v["stone_cost"], 2)
        v["gross_wt"] = round(v["gross_wt"], 3)
    for v in by_sp.values():
        v["promotion_expense"] = round(v["promotion_expense"], 2)
        v["net_amount"] = round(v["net_amount"], 2)
        v["making_cost"] = round(v["making_cost"], 2)
        v["stone_cost"] = round(v["stone_cost"], 2)
        v["gross_wt"] = round(v["gross_wt"], 3)
    detail.sort(key=lambda x: (x["branch"], -(x["promotion_expense"] or 0)))
    return tot, by_branch, by_sp, detail


@router.get("/config")
async def get_config(employee_id: str = Query(...)):
    """Zero-making auto-detection config (editable making-discount threshold)."""
    await _verify(employee_id, "view")
    return {"zero_making_threshold_pct": await get_zero_making_threshold(force=True)}


@router.put("/config")
async def update_config(employee_id: str = Query(...), payload: Dict = Body(...)):
    """Set the making-discount % at/above which a gold piece is auto-DETECTED
    as a zero-making promotion. Detection is for VISIBILITY only — it does NOT
    protect incentive GP; the manual exempt list still governs protection."""
    await _verify(employee_id, "update")
    raw = payload.get("zero_making_threshold_pct")
    if raw is None:
        raise HTTPException(400, "Provide zero_making_threshold_pct (0-100).")
    try:
        pct = float(raw)
    except (TypeError, ValueError):
        raise HTTPException(400, "zero_making_threshold_pct must be a number.")
    if not (0 <= pct <= 100):
        raise HTTPException(400, "zero_making_threshold_pct must be between 0 and 100.")
    saved = await set_zero_making_threshold(pct, by=str(employee_id))
    _bump_incentive_caches()
    return {"success": True, "zero_making_threshold_pct": saved}


@router.get("/promotion-expenses")
@cached("sales", 300)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def promotion_expenses(
    employee_id: str = Query(...),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
    branch: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    net_of_returns: bool = Query(False),
):
    """How much GP the company absorbed via zero-making offers.

    Two sets, both branch-scoped to the viewer (directors → their stores):
      • CONFIRMED — barcodes on the manual exempt list. These ALSO protect the
        salesman's incentive GP. Returned as the top-level totals/detail.
      • DETECTED — gold pieces whose MAKING discount ≥ the configured threshold
        (default 90%), i.e. the making charge was effectively given away. These
        are auto-detected for VISIBILITY only; they do NOT protect incentive GP
        until an admin adds the barcode to the exempt list. Returned under
        ``detected`` (excludes anything already on the confirmed list)."""
    await _verify(employee_id, "view")
    exempt = await get_exempt_barcodes(force=True)
    threshold_pct = await get_zero_making_threshold(force=True)

    period_label = "All time"
    date_filter: Dict = {}
    if date_from and date_to:
        date_filter = {"$gte": date_from, "$lte": date_to}
        period_label = fmt_range(date_from, date_to)
    elif year and month:
        last = calendar.monthrange(year, month)[1]
        date_filter = {"$gte": f"{year}-{month:02d}-01", "$lte": f"{year}-{month:02d}-{last}"}
        period_label = datetime(year, month, 1).strftime("%B %Y")
    elif year:
        date_filter = {"$gte": f"{year}-01-01", "$lte": f"{year}-12-31"}
        period_label = str(year)

    allowed = await get_user_allowed_branches(db, str(employee_id))
    allowed_norm = {normalize_branch(b) for b in allowed} if allowed is not None else None
    branch_set = {normalize_branch(b) for b in branch.split(",") if b.strip()} if branch else None

    # ---- CONFIRMED (manual exempt list) ----
    # GROSS (default): sale lines only — the give-away actually made.
    # NET-of-returns (net_of_returns=True): also include the exempt piece's
    # sales-RETURN lines (negative making/stone cost) so a returned promo piece
    # subtracts its give-away back out — the true company cost after returns.
    conf_tot, conf_bb, conf_sp, conf_detail = _summarize([], None, None)
    if exempt:
        cmatch: Dict = {"barcode": {"$in": exempt}}
        if not net_of_returns:
            cmatch["is_return"] = {"$ne": True}
        if date_filter:
            cmatch["date"] = date_filter
        cdocs = await db[SALES_COL].find(cmatch, _PROMO_PROJ).to_list(None)
        conf_tot, conf_bb, conf_sp, conf_detail = _summarize(cdocs, branch_set, allowed_norm)

    # ---- DETECTED (gold making discount ≥ threshold, not already exempt) ----
    # (making_amount − collected_making) / making_amount ≥ frac  ⟺
    #   collected_making ≤ making_amount · (1 − frac)   [making_amount > 0]
    # Expressed without $divide so MongoDB's planner never hits divide-by-zero.
    frac = float(threshold_pct) / 100.0
    dmatch: Dict = {
        "article_type": {"$in": ["GJW", "GCGB"]},
        "making_amount": {"$gt": 0},
        "is_return": {"$ne": True},
        "$expr": {"$lte": [
            {"$ifNull": ["$collected_making", 0]},
            {"$multiply": [{"$ifNull": ["$making_amount", 0]}, (1.0 - frac)]},
        ]},
    }
    if exempt:
        dmatch["barcode"] = {"$nin": exempt}
    if date_filter:
        dmatch["date"] = date_filter
    ddocs = await db[SALES_COL].find(dmatch, _PROMO_PROJ).to_list(None)
    det_tot, det_bb, det_sp, det_detail = _summarize(ddocs, branch_set, allowed_norm, with_disc=True)

    # ---- Per-branch TRUE store GP (same GUARDED_RAW_GP_EXPR the Sales
    # Dashboard by_branch card uses) so each branch's promotion expense can be
    # shown as a % of that branch's actual gross profit for the same period.
    branch_gp: Dict[str, float] = {}
    gp_match: Dict = {}
    if date_filter:
        gp_match["date"] = date_filter
    gp_rows = await db[SALES_COL].aggregate([
        {"$match": gp_match},
        {"$group": {"_id": "$branch", "gp": {"$sum": GUARDED_RAW_GP_EXPR}}},
    ]).to_list(None)
    for r in gp_rows:
        bn = normalize_branch(r.get("_id") or "") or (r.get("_id") or "")
        branch_gp[bn] = round(branch_gp.get(bn, 0.0) + float(r.get("gp") or 0), 2)

    def _with_gp(bb_values):
        out = []
        for b in sorted(bb_values, key=lambda x: -x["promotion_expense"]):
            b = dict(b)
            gp = branch_gp.get(normalize_branch(b.get("branch") or ""), 0.0)
            b["branch_gp"] = round(gp, 2)
            b["promo_pct_of_gp"] = round(b["promotion_expense"] / gp * 100, 2) if gp > 0 else None
            out.append(b)
        return out

    return {
        "period_label": period_label,
        "threshold_pct": threshold_pct,
        "exempt_barcode_count": len(exempt),
        "net_of_returns": net_of_returns,
        # CONFIRMED (top-level, backward-compatible)
        "totals": conf_tot,
        "by_branch": _with_gp(conf_bb.values()),
        "by_salesperson": sorted(conf_sp.values(), key=lambda x: -x["promotion_expense"]),
        "detail": conf_detail,
        # DETECTED (auto-flagged, visibility only)
        "detected": {
            "threshold_pct": threshold_pct,
            "count": det_tot["lines"],
            "totals": det_tot,
            "by_branch": _with_gp(det_bb.values()),
            "by_salesperson": sorted(det_sp.values(), key=lambda x: -x["promotion_expense"]),
            "detail": det_detail,
        },
    }



async def build_promo_summary_for_pdf(employee_id, year=None, month=None,
                                      date_from=None, date_to=None, branch=None):
    """Compact Promotion-Expense (zero-making) summary for the Sales Report PDF.

    Merges CONFIRMED + DETECTED totals & by-branch into a single block including
    the GROSS WEIGHT of gold given away. Returns None if the viewer lacks the
    incentive_exemptions permission (403) or there is nothing to show — so the
    PDF simply omits the section (mirrors the mobile card's auto-hide)."""
    try:
        data = await promotion_expenses(
            employee_id=str(employee_id), year=year, month=month,
            branch=branch, date_from=date_from, date_to=date_to,
        )
    except Exception:
        return None
    conf = data.get("totals", {}) or {}
    det = (data.get("detected", {}) or {}).get("totals", {}) or {}
    gp = round(float(conf.get("promotion_expense", 0) or 0) + float(det.get("promotion_expense", 0) or 0), 2)
    gw = round(float(conf.get("gross_wt", 0) or 0) + float(det.get("gross_wt", 0) or 0), 3)
    if gp <= 0 and gw <= 0:
        return None
    merged: Dict[str, dict] = {}
    branch_gp_map: Dict[str, float] = {}
    for src in ((data.get("by_branch") or []), ((data.get("detected") or {}).get("by_branch") or [])):
        for b in src:
            name = b.get("branch") or "\u2014"
            m = merged.setdefault(name, {"branch": name, "items": 0, "gross_wt": 0.0, "promotion_expense": 0.0})
            m["items"] += int(b.get("lines") or 0)
            m["gross_wt"] += float(b.get("gross_wt") or 0)
            m["promotion_expense"] += float(b.get("promotion_expense") or 0)
            # branch_gp is identical across confirmed/detected (same period) — capture it.
            if b.get("branch_gp") is not None:
                branch_gp_map[name] = float(b.get("branch_gp") or 0)
    by_branch = sorted(merged.values(), key=lambda x: -x["promotion_expense"])
    for m in by_branch:
        m["gross_wt"] = round(m["gross_wt"], 3)
        m["promotion_expense"] = round(m["promotion_expense"], 2)
        # promo cost as a % of that branch's TRUE store GP (null when GP<=0 → loss-making)
        bgp = branch_gp_map.get(m["branch"])
        m["branch_gp"] = round(bgp, 2) if bgp is not None else None
        m["promo_pct_of_gp"] = round(m["promotion_expense"] / bgp * 100, 2) if (bgp and bgp > 0) else None
    return {
        "gp_absorbed": gp,
        "gross_wt": gw,
        "confirmed_lines": int(conf.get("lines", 0) or 0),
        "detected_count": int((data.get("detected") or {}).get("count", 0) or 0),
        "threshold_pct": data.get("threshold_pct", 90),
        "by_branch": by_branch,
    }
