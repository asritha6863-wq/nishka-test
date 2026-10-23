"""pt.410 — Ask Nishka ⇄ Incentives. Same maths as the payout sheet / incentive slips (`_compute_slips`):
a named person ("what is my incentive", "Sunand's incentive") or a whole store ("Hamdan store incentive")
for a month — achievement %, slab, eligibility, gross, take-home share, store/HO pool, special duty,
components (gold / diamond / bills / pieces) and the store-pool distribution when configured."""
import re
from datetime import datetime
from typing import Optional

from database import db
from helpers.ai_periods import MONTHS
from helpers.branch_scope import normalize_branch

_ME = {"me", "my", "myself", "mine", "i", "self", "own"}


def _slim(s: dict) -> dict:
    sales = float(s.get("total_sales") or 0)
    return {
        "employee_id": s.get("employee_id"), "name": s.get("name"), "branch": s.get("branch"), "designation": s.get("designation"),
        "target_metric": s.get("target_metric"), "target_amount": s.get("target_amount"),
        "total_sales": s.get("total_sales"), "total_gp": s.get("total_gp"), "total_bills": s.get("total_bills"), "total_pieces": s.get("total_pieces"),
        "achievement_pct": s.get("achievement_pct"), "sales_achievement_pct": s.get("sales_achievement_pct"), "gp_achievement_pct": s.get("gp_achievement_pct"),
        "eligible": s.get("eligible"), "slab": s.get("slab_desc") or None,
        "gross_incentive": s.get("gross"), "take_home": s.get("direct"), "take_home_share_pct": (s.get("split") or {}).get("split_direct_pct"),
        "store_pool_contribution": s.get("store_pool"), "ho_pool_contribution": s.get("ho_pool"),
        "special_duty_days": s.get("special_duty_days"), "special_duty_aed": s.get("special_duty_aed"), "total_payout": s.get("total_payout"),
        "components": s.get("components"),
        "incentive_pct_of_sales": round(float(s.get("gross") or 0) / sales * 100, 2) if sales else 0,
    }


async def incentive(spec: dict, now: datetime, allowed: Optional[list], requester: dict) -> dict:
    year = spec.get("year") if isinstance(spec.get("year"), int) and 2000 < spec.get("year") < 2100 else now.year
    month = spec.get("month") if isinstance(spec.get("month"), int) and 1 <= spec.get("month") <= 12 else now.month
    period = f"{MONTHS[month]} {year}"
    aset = set(normalize_branch(b) for b in allowed) if allowed else None
    who = (spec.get("employee") or "").strip()
    branch = normalize_branch(spec["branch"]) if spec.get("branch") else None
    from routes.incentive_pool import _compute_slips

    # ---- one person -----------------------------------------------------------------------------------------
    if who or not branch:
        u = None
        if not who or who.lower() in _ME:
            u = requester
        elif who.isdigit():
            u = await db.users.find_one({"employee_id": who.zfill(3) if len(who) < 3 else who})
        if not u and who:
            cands = await db.users.find({"name": {"$regex": re.escape(who), "$options": "i"}}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1}).to_list(10)
            if len(cands) > 1 and branch:
                cands = [c for c in cands if normalize_branch(c.get("branch_id") or "") == branch] or cands
            if len(cands) > 1:
                return {"intent": "employee_incentive", "period": period, "ambiguous": [{"id": c["employee_id"], "name": c["name"], "branch": normalize_branch(c.get("branch_id") or "")} for c in cands],
                        "note": f"Several people match '{who}' — please say which one (name + branch or employee id)."}
            u = cands[0] if cands else None
        if not u:
            return {"intent": "employee_incentive", "period": period, "error": f"No employee matching '{who}'."}
        br = normalize_branch(u.get("branch_id") or u.get("branch") or "")
        if aset is not None and br and br not in aset and str(u.get("employee_id")) != str(requester.get("employee_id")):
            return {"intent": "employee_incentive", "error": "That employee is outside your branch scope."}
        slips, _split = await _compute_slips(year, month, only_employee_id=str(u.get("employee_id")))
        if not slips:
            return {"intent": "employee_incentive", "employee": u.get("name"), "employee_id": u.get("employee_id"), "branch": br, "period": period,
                    "note": f"No sales / incentive record for {u.get('name')} in {period} (no bills under this name, or not on the sales roster)."}
        return {"intent": "employee_incentive", "period": period, "slip": _slim(slips[0]),
                "definitions": {"achievement_pct": "achievement of the person's target (sales or GP, whichever is set)", "gross_incentive": "incentive earned before the split",
                                "take_home": "the staff share (take_home_share_pct) paid to the person", "store_pool_contribution": "share that goes to the store pool",
                                "incentive_pct_of_sales": "gross incentive as % of the person's sales", "slab": "incentive slab applied"}}

    # ---- a whole store ----------------------------------------------------------------------------------------
    if aset is not None and branch not in aset:
        return {"intent": "employee_incentive", "error": f"{branch} is outside your branch scope."}
    slips, split = await _compute_slips(year, month, branch=branch)
    if not slips:
        return {"intent": "employee_incentive", "period": period, "branch": branch, "note": f"No incentive records for {branch} in {period}."}
    eligible = [s for s in slips if s.get("eligible")]
    tot_sales = sum(float(s.get("total_sales") or 0) for s in slips)
    store_pool = round(sum(float(s.get("store_pool") or 0) for s in slips), 2)
    out = {
        "intent": "employee_incentive", "period": period, "branch": branch, "store": {
            "staff_count": len(slips), "eligible_count": len(eligible), "eligible_pct": round(len(eligible) / len(slips) * 100, 1) if slips else 0,
            "total_sales": round(tot_sales, 2), "total_gp": round(sum(float(s.get("total_gp") or 0) for s in slips), 2),
            "gross_incentive": round(sum(float(s.get("gross") or 0) for s in slips), 2),
            "take_home_total": round(sum(float(s.get("direct") or 0) for s in slips), 2),
            "store_pool": store_pool, "ho_pool": round(sum(float(s.get("ho_pool") or 0) for s in slips), 2),
            "special_duty_aed": round(sum(float(s.get("special_duty_aed") or 0) for s in slips), 2),
            "avg_achievement_pct": round(sum(float(s.get("achievement_pct") or 0) for s in slips) / len(slips), 1) if slips else 0,
            "incentive_pct_of_sales": round(sum(float(s.get("gross") or 0) for s in slips) / tot_sales * 100, 2) if tot_sales else 0,
            "split": split,
        },
        "staff": [{"name": s.get("name"), "employee_id": s.get("employee_id"), "achievement_pct": s.get("achievement_pct"), "eligible": s.get("eligible"),
                   "gross_incentive": s.get("gross"), "take_home": s.get("direct"), "total_sales": s.get("total_sales"), "slab": s.get("slab_desc") or None}
                  for s in sorted(slips, key=lambda x: -float(x.get("gross") or 0))[:15]],
    }
    try:
        from routes.incentive_pool import DIST_COLLECTION, DIST_ID, _effective_pcts
        dist = await db[DIST_COLLECTION].find_one({"_id": DIST_ID}) or {}
        cfg = (dist.get("store_recipients") or {}).get(branch) or []
        if cfg and store_pool:
            rows = []
            for r in _effective_pcts(cfg):
                ref = await db.users.find_one({"employee_id": str(r["employee_id"])}, {"_id": 0, "name": 1, "designation": 1}) or {}
                rows.append({"employee_id": r["employee_id"], "name": ref.get("name") or r["employee_id"], "designation": ref.get("designation") or "",
                             "pct": round(r["pct"], 2), "amount": round(store_pool * r["pct"] / 100.0, 2)})
            out["store_pool_distribution"] = rows
    except Exception:  # noqa: BLE001
        pass
    return out
