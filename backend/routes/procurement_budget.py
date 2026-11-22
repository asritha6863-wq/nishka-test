"""pt.285 — Monthly budgets per category (company-wide + per-store overrides) and the over-budget check used by approvals."""
import asyncio
import logging
import re
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes import procurement_catalog as catalog

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-budget"])
UAE = timedelta(hours=4)
SPEND_TYPES = ("purchase", "bill")
SPEND_STATUSES = ("approved", "po_created", "invoice_created", "closed")


def _r2(v) -> float:
    try:
        return round(float(v or 0), 2)
    except Exception:
        return 0.0


def current_month() -> str:
    return (datetime.now(timezone.utc) + UAE).strftime("%Y-%m")


def budgets_of(settings: dict) -> dict:
    """{category_id: {"amount": float|None, "branches": {BRANCH: float}}} — normalised."""
    out = {}
    for cid, b in (settings.get("category_budgets") or {}).items():
        if not isinstance(b, dict):
            b = {"amount": b}
        amt = b.get("amount")
        branches = {str(k).upper(): _r2(v) for k, v in (b.get("branches") or {}).items() if v not in (None, "") and _r2(v) > 0}
        if (amt not in (None, "") and _r2(amt) > 0) or branches:
            out[str(cid).lower()] = {"amount": _r2(amt) if amt not in (None, "") and _r2(amt) > 0 else None, "branches": branches}
    return out


async def budgets_for(settings: dict, month: str) -> dict:
    """pt.556 — budgets_of + the approved one-month top-ups for `month` (company and per store); `topup` = the extra included."""
    out = {k: {**v, "branches": dict(v["branches"]), "topup": 0.0} for k, v in budgets_of(settings).items()}
    async for t in db.proc_budget_topups.find({"status": "approved", "scope": "month", "month": month}, {"_id": 0, "category_id": 1, "target": 1, "amount": 1}):
        b = out.get(t["category_id"])
        if not b:
            continue
        if t.get("target") and t["target"] != "company":
            if t["target"] in b["branches"]:
                b["branches"][t["target"]] = _r2(b["branches"][t["target"]] + t["amount"])
        elif b.get("amount"):
            b["amount"] = _r2(b["amount"] + t["amount"])
            b["topup"] = _r2(b["topup"] + t["amount"])
    return out


async def approved_spend(month: str, category_id: Optional[str] = None, branch: Optional[str] = None, exclude_pr: Optional[str] = None) -> float:
    q = {"request_type": {"$in": list(SPEND_TYPES)}, "status": {"$in": list(SPEND_STATUSES)}, "approved_at": {"$regex": f"^{month}"}}
    if category_id:
        q["category_id"] = category_id
    if branch:
        q["branch"] = branch.upper()
    if exclude_pr:
        q["pr_id"] = {"$ne": exclude_pr}
    r = await db.proc_requisitions.aggregate([{"$match": q}, {"$group": {"_id": None, "v": {"$sum": "$est_total"}}}]).to_list(1)
    return _r2(r[0]["v"]) if r else 0.0


async def spent_matrix(month: str) -> dict:
    """{category_id: {"company": x, "branches": {BR: y}}} approved spend for the month (Settings card / spend endpoint)."""
    out = {}
    async for r in db.proc_requisitions.aggregate([
        {"$match": {"request_type": {"$in": list(SPEND_TYPES)}, "status": {"$in": list(SPEND_STATUSES)}, "approved_at": {"$regex": f"^{month}"}}},
        {"$group": {"_id": {"c": {"$ifNull": ["$category_id", "other"]}, "b": "$branch"}, "v": {"$sum": "$est_total"}}}]):
        c = out.setdefault(r["_id"]["c"], {"company": 0.0, "branches": {}})
        c["company"] = _r2(c["company"] + r["v"])
        c["branches"][r["_id"]["b"]] = _r2(c["branches"].get(r["_id"]["b"], 0) + r["v"])
    return out


def _line(budget: float, spent: float, amount: float, scope: str, label: str) -> dict:
    after = _r2(spent + amount)
    return {"scope": scope, "label": label, "budget": _r2(budget), "spent": _r2(spent), "after": after, "remaining": _r2(budget - spent),
            "over_by": _r2(max(0.0, after - budget)), "pct_after": round(after / budget * 100) if budget else None, "over": after > budget + 0.005}


async def snapshot(pr: dict, settings: dict, month: Optional[str] = None) -> Optional[dict]:
    """Would approving this request push the month over its category budget (company and/or this store)? None when no budget is set."""
    if (pr.get("request_type") or "purchase") not in SPEND_TYPES:
        return None
    cid = (pr.get("category_id") or "other").lower()
    month = month or current_month()
    b = (await budgets_for(settings, month)).get(cid)
    if not b:
        return None
    amount = _r2(pr.get("est_total"))
    branch = str(pr.get("branch") or "").upper()
    lines = []
    want_store = bool(branch and b["branches"].get(branch))
    spent_co, spent_br = await asyncio.gather(approved_spend(month, cid, None, pr.get("pr_id")) if b.get("amount") else asyncio.sleep(0, 0.0),
                                              approved_spend(month, cid, branch, pr.get("pr_id")) if want_store else asyncio.sleep(0, 0.0))   # pt.573 — together
    if b.get("amount"):
        lines.append(_line(b["amount"], spent_co, amount, "company", f"{pr.get('category_name') or cid} · company"))
    if want_store:
        lines.append(_line(b["branches"][branch], spent_br, amount, "store", f"{pr.get('category_name') or cid} · {branch}"))
    if not lines:
        return None
    over = [l for l in lines if l["over"]]
    worst = max(over, key=lambda l: l["over_by"]) if over else None
    return {"month": month, "category_id": cid, "amount": amount, "lines": lines, "over": bool(over),
            "headline": (f"Over budget — {worst['label']}: AED {worst['after']:,.2f} of AED {worst['budget']:,.2f} this month (+AED {worst['over_by']:,.2f})" if worst
                         else f"Within budget — {lines[0]['label']}: AED {lines[0]['after']:,.2f} of AED {lines[0]['budget']:,.2f} after this request"),
            "checked_at": datetime.now(timezone.utc).isoformat()}


# ─────────────────────────────── routes ───────────────────────────────
class BudgetsIn(BaseModel):
    category_budgets: dict


async def _ctx(request: Request):
    from routes.procurement import _ctx as ctx
    return await ctx(request)


@router.get("/budgets")
async def get_budgets(request: Request, month: Optional[str] = None):
    """Budgets + this month's approved spend per category (company + per store)."""
    actor, settings, caps = await _ctx(request)
    cats = await catalog.list_categories(include_inactive=True)
    from routes.procurement import _spend_scope
    vis = _spend_scope(actor, caps, cats, settings)
    if vis and not vis["categories"]:
        raise HTTPException(status_code=403, detail="Budgets are shown to Finance, the Chairman, the MD and the heads of each category")
    month = month if month and re.match(r"^\d{4}-(0[1-9]|1[0-2])$", month) else current_month()
    budgets = await budgets_for(settings, month)   # pt.556 — incl. this month's approved top-ups
    base_budgets = budgets_of(settings)
    spent = await spent_matrix(month)
    if vis:  # pt.500 — category viewers only see the budgets of the categories they look after
        cats = [c for c in cats if c["category_id"] in vis["categories"]]
    rows = []
    for c in cats:
        b = budgets.get(c["category_id"], {"amount": None, "branches": {}})
        base = base_budgets.get(c["category_id"], {"amount": None, "branches": {}})   # the editable budget (top-ups are not baked in)
        s = spent.get(c["category_id"], {"company": 0.0, "branches": {}})
        rows.append({"category_id": c["category_id"], "name": c["name"], "color": c["color"], "is_active": c.get("is_active", True), "amount": base["amount"], "branches": base["branches"],
                     "topup": b.get("topup") or 0.0, "amount_effective": b["amount"], "branches_effective": b["branches"],
                     "spent": s["company"], "spent_branches": s["branches"],
                     "remaining": _r2(b["amount"] - s["company"]) if b["amount"] else None, "pct": round(s["company"] / b["amount"] * 100) if b["amount"] else None})
    return {"month": month, "can_edit": bool(caps["finance"] or caps["admin"]), "rows": rows, "total_budget": _r2(sum(r["amount"] or 0 for r in rows)),
            "scope": vis or {"department": None, "limited": False, "categories": None},
            "total_spent": _r2(sum(r["spent"] for r in rows if r["amount"])), "branches": sorted({b for r in rows for b in r["branches"]} | {b for r in rows for b in r["spent_branches"]})}


@router.put("/budgets")
async def put_budgets(body: BudgetsIn, request: Request):
    """Finance (or admin) sets {category_id: {amount, branches: {BRANCH: amount}}}; blank / 0 clears."""
    from routes.procurement import _audit, get_settings, SETTINGS_KEY, _now
    actor, settings, caps = await _ctx(request)
    if not (caps["finance"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only Finance or SuperAdmin can set budgets")
    cats = {c["category_id"] for c in await catalog.list_categories(include_inactive=True)}
    clean = {}
    for cid, b in (body.category_budgets or {}).items():
        cid = str(cid).lower()
        if cid not in cats:
            raise HTTPException(status_code=400, detail=f"Unknown category '{cid}'")
        if not isinstance(b, dict):
            b = {"amount": b}
        amt = b.get("amount")
        if amt not in (None, "") and _r2(amt) < 0:
            raise HTTPException(status_code=400, detail="Budgets must be ≥ 0")
        branches = {}
        for br, v in (b.get("branches") or {}).items():
            if v in (None, ""):
                continue
            if _r2(v) < 0:
                raise HTTPException(status_code=400, detail="Store budgets must be ≥ 0")
            if _r2(v) > 0:
                branches[str(br).strip().upper()] = _r2(v)
        entry = {"amount": _r2(amt) if amt not in (None, "") and _r2(amt) > 0 else None, "branches": branches}
        if entry["amount"] or branches:
            clean[cid] = entry
    await db.proc_settings.update_one({"key": SETTINGS_KEY}, {"$set": {"category_budgets": clean, "budgets_updated_at": _now(), "budgets_updated_by": actor.get("employee_id")}}, upsert=True)
    await _audit(actor, "budgets_updated", "settings", SETTINGS_KEY, note=", ".join(f"{k}: {v['amount'] or '—'}{' +' + str(len(v['branches'])) + ' store(s)' if v['branches'] else ''}" for k, v in sorted(clean.items())) or "all cleared")
    return await get_budgets(request)
