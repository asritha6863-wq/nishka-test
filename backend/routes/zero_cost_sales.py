"""pt.252 — Zero-cost report: gold (GJW/GCGB) SALE rows that collected a
making or stone charge but recorded ZERO cost — profit is overstated because
the purchase cost is missing. Finance can list them per branch/month, export a
CSV, or enter the missing cost inline (GP recalculates immediately).

pt.262 — a STONE cost only applies when the item has stone weight (explicit
`stone_wt`, else gross − net; gross == net → no stone). Rows that collected a
stone charge WITHOUT stone weight are an anomaly: kept visible (greyed, "no
stone wt") but never asked for a stone cost."""
import csv
import io
import logging
import re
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
STONE_WT_MIN = 0.001  # grams — weights are keyed to 3 decimals, so any 0.001 g (gross − net) is real stone weight
_PROJ = {"_id": 1, "invoice_no": 1, "date": 1, "branch": 1, "product": 1, "barcode": 1, "article_type": 1, "purity": 1,
         "net_amount": 1, "gross_wt": 1, "net_wt": 1, "stone_wt": 1, "collected_making": 1, "making_cost": 1,
         "stone_collected": 1, "stone_cost": 1,
         "sales_person": 1, "upload_batch_id": 1, "cost_fixed_at": 1, "cost_fixed_by": 1, "cost_fixed_from": 1}

# Rows still missing a cost. Stone-only or making-only gaps both count.
_MATCH = {
    "article_type": {"$in": GOLD}, "is_return": {"$ne": True}, "net_amount": {"$gt": 0},
    "$or": [
        {"collected_making": {"$gt": 0}, "$or": [{"making_cost": {"$in": [0, None]}}, {"making_cost": {"$exists": False}}]},
        {"stone_collected": {"$gt": 0}, "$or": [{"stone_cost": {"$in": [0, None]}}, {"stone_cost": {"$exists": False}}]},
    ],
}


def _stone_wt(r: dict) -> float:
    """Explicit Stone Wt when the file had it, else gross − net (never negative). Rounded to 3 dp FIRST so
    1.434 − 1.429 (= 0.00499… in floating point) counts as the 0.005 g it really is."""
    sw = r.get("stone_wt")
    if isinstance(sw, (int, float)) and round(float(sw), 3) >= STONE_WT_MIN:
        return round(float(sw), 3)
    diff = round(float(r.get("gross_wt") or 0) - float(r.get("net_wt") or 0), 3)
    return diff if diff >= STONE_WT_MIN else 0.0


def _has_stone(r: dict) -> bool:
    return _stone_wt(r) > 0


def _stone_anomaly(r: dict) -> bool:
    """Stone charge collected but the item has no stone weight."""
    return (r.get("stone_collected") or 0) > 0 and not _has_stone(r)


def _issue(r: dict) -> str:
    mk = (r.get("collected_making") or 0) > 0 and not (r.get("making_cost") or 0)
    st = (r.get("stone_collected") or 0) > 0 and not (r.get("stone_cost") or 0) and _has_stone(r)
    return "both" if mk and st else ("making" if mk else ("stone" if st else "none"))


def _gp(r: dict) -> float:
    return round((r.get("collected_making") or 0) - (r.get("making_cost") or 0) + (r.get("stone_collected") or 0) - (r.get("stone_cost") or 0), 2)


def _ser(r: dict) -> dict:
    return {"id": str(r["_id"]), "invoice_no": r.get("invoice_no"), "date": r.get("date"), "branch": r.get("branch"),
            "product": r.get("product"), "barcode": r.get("barcode"), "article_type": r.get("article_type"), "purity": r.get("purity"),
            "net_amount": round(float(r.get("net_amount") or 0), 2), "gross_wt": r.get("gross_wt"), "net_wt": r.get("net_wt"),
            "stone_wt": _stone_wt(r), "has_stone": _has_stone(r), "stone_anomaly": _stone_anomaly(r),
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
    fixable_all = 0
    anomaly_all = 0
    for r in all_rows:
        k = (r.get("branch") or "?", (r.get("date") or "")[:7])
        g = groups.setdefault(k, {"branch": k[0], "month": k[1], "count": 0, "anomaly": 0, "net": 0.0, "overstated": 0.0})
        if _issue(r) != "none":
            g["count"] += 1
            g["net"] += float(r.get("net_amount") or 0)
            g["overstated"] += _gp(r)
            fixable_all += 1
        else:  # stone charge without stone weight — shown greyed, not counted as missing cost
            g["anomaly"] += 1
            anomaly_all += 1
    rows = all_rows
    if branch.strip():
        rows = [r for r in rows if normalize_branch(r.get("branch")) == normalize_branch(branch)]
    if month.strip():
        rows = [r for r in rows if (r.get("date") or "").startswith(month.strip())]
    # fixable rows first, anomalies at the bottom of each list
    rows = sorted(rows, key=lambda r: 1 if _issue(r) == "none" else 0)
    ingot_missing = len([r for r in rows if _issue(r) in ("making", "both") and re.match(r"^\s*24", str(r.get("purity") or ""))
                         and "INGOT" in str(r.get("product") or "").upper()])
    return {"rows": [_ser(r) for r in rows[:limit]], "total": len(rows), "total_all": fixable_all, "total_anomaly": anomaly_all,
            "ingot_missing": ingot_missing,
            "groups": sorted([{**g, "net": round(g["net"], 2), "overstated": round(g["overstated"], 2)} for g in groups.values()
                              if g["count"] or g["anomaly"]],
                             key=lambda g: (g["month"], g["branch"]), reverse=True),
            "allowed_branches": allowed}


@router.post("/rescan-stone-alerts")
async def rescan_stone_alerts(request: Request):
    """pt.387 — re-check every past 'stone charge without stone weight' alert with the 3-dp rule: alerts whose rows
    all turn out to have real stone weight (e.g. gross 1.434 / net 1.429) are cleared — their unread in-app
    notifications are marked read and the alert event is stamped `cleared_at`; alerts with rows that still have
    gross == net stay (count corrected)."""
    actor, allowed = await _scope(request)
    if allowed is not None:
        raise HTTPException(status_code=403, detail="Finance / HO only")
    checked = cleared = still = rows_cleared = 0
    details = []
    async for ev in db["security_events"].find({"type": "stone_anomaly_alert"}, {"_id": 1, "batch_id": 1, "file_name": 1, "count": 1, "cleared_at": 1}):
        checked += 1
        in_system = await db[SALES].count_documents({"upload_batch_id": ev.get("batch_id")}, limit=1)
        bad = [r async for r in db[SALES].find({"upload_batch_id": ev.get("batch_id"), "stone_collected": {"$gt": 0}}, _PROJ) if _stone_anomaly(r)]
        was = int(ev.get("count") or 0)
        if bad:
            still += 1
            rows_cleared += max(0, was - len(bad))
            if len(bad) != was:
                await db["security_events"].update_one({"_id": ev["_id"]}, {"$set": {"count": len(bad), "recounted_at": datetime.now(timezone.utc).isoformat()}})
            details.append({"file_name": ev.get("file_name"), "batch_id": ev.get("batch_id"), "was": was, "now": len(bad), "status": "still_no_stone_wt"})
            continue
        cleared += 1
        rows_cleared += was if in_system else 0
        now = datetime.now(timezone.utc).isoformat()
        reason = "3-dp stone weight present" if in_system else "rows no longer in the system (batch deleted / re-uploaded)"
        await db["security_events"].update_one({"_id": ev["_id"]}, {"$set": {"cleared_at": now, "cleared_by": actor.get("employee_id"), "cleared_reason": reason}})
        await db.notifications.update_many({"notification_type": "sales_stone_anomaly", "reference_id": ev.get("batch_id")},
                                           {"$set": {"is_read": True, "resolved_at": now, "resolved_note": "Cleared — " + reason}})
        details.append({"file_name": ev.get("file_name"), "batch_id": ev.get("batch_id"), "was": was, "now": 0, "status": "cleared" if in_system else "batch_removed"})
    await log_audit(actor.get("employee_id") or "", "zero_cost_stone_rescan", f"checked {checked} alerts · cleared {cleared} · still {still} · rows cleared {rows_cleared}")
    return {"checked": checked, "cleared": cleared, "still_anomalies": still, "rows_cleared": rows_cleared, "details": details}


@router.get("/export.csv")
async def export_zero_cost(request: Request, branch: str = Query(""), month: str = Query("")):
    actor, allowed = await _scope(request)
    rows = await _fetch(allowed, branch, month)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Branch", "Invoice", "Barcode", "Product", "Purity", "Salesperson", "Net (AED)", "Gross Wt", "Net Wt", "Stone Wt",
                "Making Collected", "Making Cost", "Stone Collected", "Stone Cost", "Missing", "GP as recorded"])
    for r in rows:
        s = _ser(r)
        d = s["date"] or ""
        missing = s["issue"] if s["issue"] != "none" else ""
        if s["stone_anomaly"]:
            missing = (missing + " · " if missing else "") + "stone charge without stone wt"
        w.writerow([f"{d[8:10]}/{d[5:7]}/{d[0:4]}" if len(d) >= 10 else d, s["branch"], s["invoice_no"], s["barcode"], s["product"], s["purity"], s["sales_person"],  # date-fmt-ok
                    s["net_amount"], s["gross_wt"], s["net_wt"], s["stone_wt"], s["collected_making"], s["making_cost"], s["stone_collected"], s["stone_cost"], missing, s["gp_now"]])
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
        if fld == "stone_cost" and not _has_stone(row):
            raise HTTPException(status_code=400, detail="This item has no stone weight (gross = net) — a stone cost cannot be entered")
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
    still = _issue(after)
    return {"success": True, "row": _ser(after), "gp_before": _gp(row), "gp_after": _gp(after), "still_missing": still if still != "none" else None}


# ── pt.264 — Bulk fill: one per-gram making cost for every cost-missing 24K ingot row ──
BULK_MAX_PER_GRAM = 50.0  # AED/g sanity ceiling (highest making cost on file ≈ 49/g)
_INGOT_MATCH = {"purity": {"$regex": "^\\s*24", "$options": "i"}, "product": {"$regex": "INGOT", "$options": "i"},
                "collected_making": {"$gt": 0}, "net_wt": {"$gt": 0},
                "$or": [{"making_cost": {"$in": [0, None]}}, {"making_cost": {"$exists": False}}]}


async def _ingot_rows(allowed, month: str, branch: str) -> list:
    q = {"article_type": {"$in": GOLD}, "is_return": {"$ne": True}, "net_amount": {"$gt": 0}, **_INGOT_MATCH}
    if month.strip():
        q["date"] = {"$regex": f"^{month.strip()}"}
    rows = [r async for r in db[SALES].find(q, _PROJ).sort([("date", 1), ("invoice_no", 1)]).limit(5000)]
    rows = [r for r in rows if _in_scope(r, allowed)]
    if branch.strip():
        rows = [r for r in rows if normalize_branch(r.get("branch")) == normalize_branch(branch)]
    return rows


def _bulk_plan(rows: list, per_gram: float) -> dict:
    apply, skipped = [], []
    for r in rows:
        cost = round(per_gram * float(r.get("net_wt") or 0), 2)
        collected = float(r.get("collected_making") or 0)
        if collected > 0 and cost > collected * 3:
            skipped.append({**_ser(r), "proposed_cost": cost, "reason": f"AED {cost:,.2f} is more than 3× the collected making (AED {collected:,.2f})"})
        else:
            apply.append({**_ser(r), "proposed_cost": cost})
    return {"apply": apply, "skipped": skipped, "count": len(apply), "total_net_wt": round(sum(float(a["net_wt"] or 0) for a in apply), 3),
            "total_cost": round(sum(a["proposed_cost"] for a in apply), 2),
            "gp_reduction": round(sum(a["proposed_cost"] for a in apply), 2)}


def _valid_month(m: str) -> bool:
    return bool(re.match(r"^\d{4}-\d{2}$", (m or "").strip()))


@router.get("/bulk-preview")
async def bulk_preview(request: Request, month: str = Query(""), branch: str = Query(""), per_gram: float = Query(0.0)):
    """Cost-missing 24K INGOT rows in the month (and branch) + what `per_gram` would do to them."""
    actor, allowed = await _scope(request)
    if not _valid_month(month):
        raise HTTPException(status_code=400, detail="month is required as YYYY-MM")
    rows = await _ingot_rows(allowed, month, branch)
    plan = _bulk_plan(rows, per_gram) if per_gram > 0 else {"apply": [], "skipped": [], "count": 0, "total_net_wt": round(sum(float(r.get("net_wt") or 0) for r in rows), 3), "total_cost": 0.0, "gp_reduction": 0.0}
    return {"month": month, "branch": branch, "per_gram": per_gram, "rows_missing": len(rows), "max_per_gram": BULK_MAX_PER_GRAM,
            "sample": [_ser(r) for r in rows[:5]], **plan, "apply": plan["apply"][:200]}


@router.post("/bulk-making-cost")
async def bulk_making_cost(request: Request, body: dict = Body(...)):
    """{month:'YYYY-MM', branch?:'', per_gram: 1.75} → making_cost = per_gram × net_wt on
    every cost-missing 24K INGOT row in scope (rows over 3× collected are skipped)."""
    actor, allowed = await _scope(request)
    month = str(body.get("month") or "").strip()
    branch = str(body.get("branch") or "").strip()
    if not _valid_month(month):
        raise HTTPException(status_code=400, detail="month is required as YYYY-MM")
    try:
        per_gram = round(float(body.get("per_gram")), 4)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="per_gram must be a number (AED per gram)")
    if per_gram <= 0:
        raise HTTPException(status_code=400, detail="per_gram must be greater than 0")
    if per_gram > BULK_MAX_PER_GRAM:
        raise HTTPException(status_code=400, detail=f"per_gram AED {per_gram:,.2f} is above the AED {BULK_MAX_PER_GRAM:,.0f}/g sanity limit — please re-check")
    rows = await _ingot_rows(allowed, month, branch)
    plan = _bulk_plan(rows, per_gram)
    if not plan["apply"]:
        return {"success": True, "updated": 0, "skipped": len(plan["skipped"]), "total_cost": 0.0, "message": "No cost-missing 24K ingot rows to fill"}
    now = datetime.now(timezone.utc).isoformat()
    by_id = {str(r["_id"]): r for r in rows}
    updated = 0
    for a in plan["apply"]:
        row = by_id[a["id"]]
        prev = row.get("cost_fixed_from") or {}
        res = await db[SALES].update_one(
            {"_id": row["_id"], "$or": [{"making_cost": {"$in": [0, None]}}, {"making_cost": {"$exists": False}}]},
            {"$set": {"making_cost": a["proposed_cost"], "cost_fixed_by": actor.get("employee_id"), "cost_fixed_at": now,
                      "cost_fixed_bulk": {"per_gram": per_gram, "month": month, "branch": branch or None},
                      "cost_fixed_from": {**prev, **({"making_cost": row.get("making_cost")} if "making_cost" not in prev else {})}}})
        updated += res.modified_count
    _invalidate_caches()
    await log_audit(employee_id=actor.get("employee_id", ""), action="sales_cost_bulk_fixed",
                    details=f"24K INGOT making cost AED {per_gram:,.2f}/g × {updated} rows · {month}{(' · ' + branch) if branch else ''} · "
                            f"{plan['total_net_wt']:,.3f} g → AED {plan['total_cost']:,.2f} added cost · {len(plan['skipped'])} skipped (>3× collected)")
    return {"success": True, "updated": updated, "skipped": len(plan["skipped"]), "skipped_rows": plan["skipped"][:50],
            "total_net_wt": plan["total_net_wt"], "total_cost": plan["total_cost"], "per_gram": per_gram, "month": month, "branch": branch}
