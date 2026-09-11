"""pt.252 — Zero-cost report: gold (GJW/GCGB) SALE rows that collected a
making or stone charge but recorded ZERO cost — profit is overstated because
the purchase cost is missing. Finance can list them per branch/month, export a
CSV, or enter the missing cost inline (GP recalculates immediately)."""
import csv
import io
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from database import db
from helpers.audit import log_audit
from helpers.branch_scope import normalize_branch
from routes.unassigned_sales import _in_scope, _invalidate_caches, _oid, _scope

router = APIRouter(prefix="/api/sales/zero-cost", tags=["Zero-Cost Sales"])
logger = logging.getLogger(__name__)
SALES = "sales_invoices"
GOLD = ["GJW", "GCGB"]
_PROJ = {"_id": 1, "invoice_no": 1, "date": 1, "branch": 1, "product": 1, "barcode": 1, "article_type": 1, "purity": 1,
         "net_amount": 1, "gross_wt": 1, "collected_making": 1, "making_cost": 1, "stone_collected": 1, "stone_cost": 1,
         "sales_person": 1, "upload_batch_id": 1, "cost_fixed_at": 1, "cost_fixed_by": 1, "cost_fixed_from": 1}

# Rows still missing a cost. Stone-only or making-only gaps both count.
_MATCH = {
    "article_type": {"$in": GOLD}, "is_return": {"$ne": True}, "net_amount": {"$gt": 0},
    "$or": [
        {"collected_making": {"$gt": 0}, "$or": [{"making_cost": {"$in": [0, None]}}, {"making_cost": {"$exists": False}}]},
        {"stone_collected": {"$gt": 0}, "$or": [{"stone_cost": {"$in": [0, None]}}, {"stone_cost": {"$exists": False}}]},
    ],
}


def _issue(r: dict) -> str:
    mk = (r.get("collected_making") or 0) > 0 and not (r.get("making_cost") or 0)
    st = (r.get("stone_collected") or 0) > 0 and not (r.get("stone_cost") or 0)
    return "both" if mk and st else ("making" if mk else "stone")


def _gp(r: dict) -> float:
    return round((r.get("collected_making") or 0) - (r.get("making_cost") or 0) + (r.get("stone_collected") or 0) - (r.get("stone_cost") or 0), 2)


def _ser(r: dict) -> dict:
    return {"id": str(r["_id"]), "invoice_no": r.get("invoice_no"), "date": r.get("date"), "branch": r.get("branch"),
            "product": r.get("product"), "barcode": r.get("barcode"), "article_type": r.get("article_type"), "purity": r.get("purity"),
            "net_amount": round(float(r.get("net_amount") or 0), 2), "gross_wt": r.get("gross_wt"),
            "collected_making": round(float(r.get("collected_making") or 0), 2), "making_cost": round(float(r.get("making_cost") or 0), 2),
            "stone_collected": round(float(r.get("stone_collected") or 0), 2), "stone_cost": round(float(r.get("stone_cost") or 0), 2),
            "sales_person": r.get("sales_person"), "upload_batch_id": r.get("upload_batch_id"), "issue": _issue(r), "gp_now": _gp(r)}


async def _fetch(allowed, branch: str = "", month: str = "", batch_id: str = "") -> list:
    q = dict(_MATCH)
    if batch_id.strip():
        q["upload_batch_id"] = batch_id.strip()
    if month.strip():
        q["date"] = {"$regex": f"^{month.strip()}"}
    rows = [r async for r in db[SALES].find(q, _PROJ).sort([("date", -1), ("invoice_no", 1)]).limit(5000)]
    rows = [r for r in rows if _in_scope(r, allowed)]
    if branch.strip():
        rows = [r for r in rows if normalize_branch(r.get("branch")) == normalize_branch(branch)]
    return rows


@router.get("")
async def list_zero_cost(request: Request, branch: str = Query(""), month: str = Query(""), batch_id: str = Query(""), limit: int = Query(300, ge=1, le=2000)):
    actor, allowed = await _scope(request)
    all_rows = await _fetch(allowed, "", "", batch_id)
    groups: dict = {}
    for r in all_rows:
        k = (r.get("branch") or "?", (r.get("date") or "")[:7])
        g = groups.setdefault(k, {"branch": k[0], "month": k[1], "count": 0, "net": 0.0, "overstated": 0.0})
        g["count"] += 1
        g["net"] += float(r.get("net_amount") or 0)
        g["overstated"] += _gp(r)
    rows = all_rows
    if branch.strip():
        rows = [r for r in rows if normalize_branch(r.get("branch")) == normalize_branch(branch)]
    if month.strip():
        rows = [r for r in rows if (r.get("date") or "").startswith(month.strip())]
    return {"rows": [_ser(r) for r in rows[:limit]], "total": len(rows), "total_all": len(all_rows),
            "groups": sorted([{**g, "net": round(g["net"], 2), "overstated": round(g["overstated"], 2)} for g in groups.values()],
                             key=lambda g: (g["month"], g["branch"]), reverse=True),
            "allowed_branches": allowed}


@router.get("/export.csv")
async def export_zero_cost(request: Request, branch: str = Query(""), month: str = Query("")):
    actor, allowed = await _scope(request)
    rows = await _fetch(allowed, branch, month)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Branch", "Invoice", "Barcode", "Product", "Purity", "Salesperson", "Net (AED)", "Gross Wt", "Making Collected", "Making Cost", "Stone Collected", "Stone Cost", "Missing", "GP as recorded"])
    for r in rows:
        s = _ser(r)
        d = s["date"] or ""
        w.writerow([f"{d[8:10]}/{d[5:7]}/{d[0:4]}" if len(d) >= 10 else d, s["branch"], s["invoice_no"], s["barcode"], s["product"], s["purity"], s["sales_person"],  # date-fmt-ok
                    s["net_amount"], s["gross_wt"], s["collected_making"], s["making_cost"], s["stone_collected"], s["stone_cost"], s["issue"], s["gp_now"]])
    fname = f"zero_cost_rows_{(month or 'all').replace('-', '')}{('_' + branch.replace(' ', '_')) if branch else ''}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/fix")
async def fix_zero_cost(request: Request, body: dict = Body(...)):
    """Enter the missing purchase cost for one row. Only fields supplied are changed."""
    actor, allowed = await _scope(request)
    rid = str(body.get("id") or "").strip()
    if not rid:
        raise HTTPException(status_code=400, detail="id is required")
    row = await db[SALES].find_one({"_id": _oid(rid)}, _PROJ)
    if not row or not _in_scope(row, allowed):
        raise HTTPException(status_code=404, detail="Row not found (or outside your branches)")
    if row.get("article_type") not in GOLD:
        raise HTTPException(status_code=400, detail="Only gold (GJW/GCGB) rows can be cost-fixed here")
    updates: dict = {}
    for fld, coll in (("making_cost", "collected_making"), ("stone_cost", "stone_collected")):
        if body.get(fld) is None or body.get(fld) == "":
            continue
        try:
            v = round(float(body[fld]), 2)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail=f"{fld} must be a number")
        if v < 0:
            raise HTTPException(status_code=400, detail=f"{fld} cannot be negative")
        collected = float(row.get(coll) or 0)
        if collected > 0 and v > collected * 3:
            raise HTTPException(status_code=400, detail=f"{fld} AED {v:,.2f} is more than 3× the collected charge (AED {collected:,.2f}) — please re-check")
        updates[fld] = v
    if not updates:
        raise HTTPException(status_code=400, detail="Enter a making cost and/or stone cost")
    before = {k: row.get(k) for k in updates}
    now = datetime.now(timezone.utc).isoformat()
    await db[SALES].update_one({"_id": row["_id"]}, {"$set": {**updates, "cost_fixed_by": actor.get("employee_id"), "cost_fixed_at": now,
                                                         "cost_fixed_from": {**(row.get("cost_fixed_from") or {}), **{k: v for k, v in before.items() if k not in (row.get("cost_fixed_from") or {})}}}})
    _invalidate_caches()
    after = {**row, **updates}
    await log_audit(employee_id=actor.get("employee_id", ""), action="sales_cost_fixed",
                    details=f"{row.get('invoice_no')} · {row.get('branch')} · {row.get('product') or ''}: " + ", ".join(f"{k} {before[k] or 0} → {v}" for k, v in updates.items()) + f" · GP {_gp(row):,.2f} → {_gp(after):,.2f}")
    return {"success": True, "row": _ser(after), "gp_before": _gp(row), "gp_after": _gp(after), "still_missing": _issue(after) if ((after.get("collected_making") or 0) > 0 and not after.get("making_cost")) or ((after.get("stone_collected") or 0) > 0 and not after.get("stone_cost")) else None}
