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
from fastapi import APIRouter, HTTPException, Query, Body
from typing import Optional, Dict, List
from datetime import datetime, timezone
import calendar
import logging

from database import db
from helpers.incentive_exempt import (
    EXEMPT_COLLECTION, get_exempt_barcodes, bump_exempt_cache, _norm,
)
from helpers.permissions import verify_permission, is_full_access
from helpers.branch_scope import get_user_allowed_branches, normalize_branch

router = APIRouter(prefix="/api/incentive-exemptions", tags=["Incentive Exemptions"])
logger = logging.getLogger(__name__)

SALES_COL = "sales_invoices"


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
    bump_exempt_cache()
    return {"success": True, "added": added, "skipped_already_present": skipped,
            "total_active": len(await get_exempt_barcodes(force=True))}


@router.delete("/barcodes/{barcode}")
async def remove_barcode(barcode: str, employee_id: str = Query(...)):
    """Remove a barcode from the exempt list (its GP is penalised again)."""
    await _verify(employee_id, "delete")
    code = _norm(barcode)
    res = await db[EXEMPT_COLLECTION].delete_one({"barcode": code})
    bump_exempt_cache()
    if res.deleted_count == 0:
        raise HTTPException(404, f"Barcode {code} not found in the exempt list.")
    return {"success": True, "removed": code}


@router.get("/promotion-expenses")
async def promotion_expenses(
    employee_id: str = Query(...),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
    branch: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    """How much GP the company absorbed via zero-making offers (= the making +
    stone cost we exclude from salesmen's incentive GP), broken down by branch,
    salesperson and product. Branch-scoped to the viewer (directors → their
    stores only)."""
    await _verify(employee_id, "view")
    exempt = await get_exempt_barcodes(force=True)

    period_label = "All time"
    match: Dict = {"barcode": {"$in": exempt}}
    if date_from and date_to:
        match["date"] = {"$gte": date_from, "$lte": date_to}
        period_label = f"{date_from} → {date_to}"
    elif year and month:
        last = calendar.monthrange(year, month)[1]
        match["date"] = {"$gte": f"{year}-{month:02d}-01", "$lte": f"{year}-{month:02d}-{last}"}
        period_label = datetime(year, month, 1).strftime("%B %Y")
    elif year:
        match["date"] = {"$gte": f"{year}-01-01", "$lte": f"{year}-12-31"}
        period_label = str(year)

    allowed = await get_user_allowed_branches(db, str(employee_id))
    allowed_norm = {normalize_branch(b) for b in allowed} if allowed is not None else None
    branch_set = {normalize_branch(b) for b in branch.split(",") if b.strip()} if branch else None

    base_totals = {"lines": 0, "pieces": 0, "bills": 0, "making_cost": 0.0,
                   "stone_cost": 0.0, "promotion_expense": 0.0, "net_amount": 0.0,
                   "collected_making": 0.0}
    if not exempt:
        return {"period_label": period_label, "exempt_barcode_count": 0,
                "totals": base_totals, "by_branch": [], "by_salesperson": [], "detail": []}

    proj = {"_id": 0, "barcode": 1, "product": 1, "article_type": 1, "branch": 1,
            "sales_person": 1, "date": 1, "invoice_no": 1, "net_amount": 1,
            "making_cost": 1, "stone_cost": 1, "collected_making": 1,
            "stone_collected": 1, "pcs": 1, "is_return": 1}
    docs = await db[SALES_COL].find(match, proj).to_list(None)

    tot = dict(base_totals)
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
        pcs = int(d.get("pcs") or 0)
        inv = d.get("invoice_no")
        sp = d.get("sales_person") or "—"
        tot["lines"] += 1
        tot["pieces"] += pcs
        tot["making_cost"] += mc
        tot["stone_cost"] += sc
        tot["promotion_expense"] += promo
        tot["net_amount"] += net
        tot["collected_making"] += cm
        if inv and not d.get("is_return"):
            bills.add(inv)
        bb = by_branch.setdefault(b, {"branch": b, "lines": 0, "pieces": 0,
                                      "promotion_expense": 0.0, "net_amount": 0.0})
        bb["lines"] += 1
        bb["pieces"] += pcs
        bb["promotion_expense"] += promo
        bb["net_amount"] += net
        ss = by_sp.setdefault(sp, {"sales_person": sp, "branch": b, "lines": 0,
                                   "pieces": 0, "promotion_expense": 0.0, "net_amount": 0.0})
        ss["lines"] += 1
        ss["pieces"] += pcs
        ss["promotion_expense"] += promo
        ss["net_amount"] += net
        detail.append({
            "barcode": d.get("barcode"), "product": d.get("product") or "",
            "article_type": d.get("article_type") or "", "branch": b,
            "sales_person": sp, "date": d.get("date"), "invoice_no": inv,
            "net_amount": round(net, 2), "making_cost": round(mc, 2),
            "stone_cost": round(sc, 2), "collected_making": round(cm, 2),
            "stone_collected": round(float(d.get("stone_collected") or 0), 2),
            "pieces": pcs, "promotion_expense": promo,
        })

    tot["bills"] = len(bills)
    for k in ("making_cost", "stone_cost", "promotion_expense", "net_amount", "collected_making"):
        tot[k] = round(tot[k], 2)
    for v in by_branch.values():
        v["promotion_expense"] = round(v["promotion_expense"], 2)
        v["net_amount"] = round(v["net_amount"], 2)
    for v in by_sp.values():
        v["promotion_expense"] = round(v["promotion_expense"], 2)
        v["net_amount"] = round(v["net_amount"], 2)
    detail.sort(key=lambda x: (x["branch"], -(x["promotion_expense"] or 0)))

    return {
        "period_label": period_label,
        "exempt_barcode_count": len(exempt),
        "totals": tot,
        "by_branch": sorted(by_branch.values(), key=lambda x: -x["promotion_expense"]),
        "by_salesperson": sorted(by_sp.values(), key=lambda x: -x["promotion_expense"]),
        "detail": detail,
    }
