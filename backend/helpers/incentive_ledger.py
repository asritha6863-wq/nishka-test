"""pt.361 — Finance ledger for closed incentive months + carry-forward adjustments.

For a month at/below the "books closed through" cutoff, Finance (107), HR (110), 007 and SuperAdmin can still see,
per salesperson: Paid (incentive as originally calculated + top-ups HR marked PAID), Recalculated now, Difference
(+ still due / − overpaid). The net difference of all closed months (from LEDGER_FROM) is shown in the next open
month's Payout Sheet as "Adjustment (prior months)" and only changes the payable once Finance taps Apply."""
import asyncio
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from database import db
from helpers import incentive_books as ib

LEDGER_FROM = (2026, 3)                  # first month with incentive audits / settlements
LEDGER_VIEWER_IDS = {"007", "107", "110"}
CACHE = "incentive_ledger_cache"
ADJ = "incentive_adjustments"
CACHE_TTL_H = 12


async def can_view_ledger(employee_id: Optional[str]) -> bool:
    eid = str(employee_id or "").strip()
    if not eid:
        return False
    if eid in LEDGER_VIEWER_IDS:
        return True
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "role": 1, "is_admin": 1})
    if not u:
        return False
    if (u.get("role") or "").lower() in {"superadmin", "hr"} or u.get("is_admin"):
        return True
    ps = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "finance_ids": 1}) or {}
    return eid in {str(x) for x in (ps.get("finance_ids") or [])}


def ledger_rows(raw_rows: list, settled_by_emp: dict) -> list:
    out = []
    for r in raw_rows:
        eid = str(r.get("employee_id") or "")
        base = round(float(r.get("direct_before_fix") or 0), 2)
        topup_paid = round(float(settled_by_emp.get(eid, 0.0)), 2)
        now_direct = round(float(r.get("direct_now") or 0), 2)
        pool_now = round(float(r.get("full_pool_share") or 0), 2)
        pool_topup = round(float(r.get("pool_topup_owed") or 0), 2)
        paid_direct = round(base + topup_paid, 2)
        paid_pool = round(pool_now - pool_topup, 2)
        diff_direct = round(now_direct - paid_direct, 2)
        diff_pool = pool_topup
        paid_total = round(paid_direct + paid_pool, 2)
        now_total = round(now_direct + pool_now, 2)
        difference = round(diff_direct + diff_pool, 2)
        if paid_total <= 0 and now_total <= 0:
            continue
        out.append({
            "employee_id": eid, "name": r.get("name"), "branch": r.get("branch"),
            "paid_direct_base": base, "paid_topup": topup_paid, "paid_direct": paid_direct, "now_direct": now_direct, "diff_direct": diff_direct,
            "paid_pool": paid_pool, "now_pool": pool_now, "diff_pool": diff_pool,
            "paid_total": paid_total, "now_total": now_total, "difference": difference,
            "status": "due" if difference >= 0.5 else "overpaid" if difference <= -0.5 else "settled",
        })
    out.sort(key=lambda x: -abs(x["difference"]))
    return out


def ledger_totals(rows: list) -> dict:
    return {
        "people": len(rows),
        "paid_total": round(sum(r["paid_total"] for r in rows), 2),
        "now_total": round(sum(r["now_total"] for r in rows), 2),
        "difference": round(sum(r["difference"] for r in rows), 2),
        "due": round(sum(r["difference"] for r in rows if r["difference"] > 0), 2),
        "overpaid": round(sum(-r["difference"] for r in rows if r["difference"] < 0), 2),
        "due_count": sum(1 for r in rows if r["status"] == "due"),
        "overpaid_count": sum(1 for r in rows if r["status"] == "overpaid"),
    }


async def settled_topups(year: int, month: int) -> dict:
    out: dict = {}
    async for s in db.incentive_settlements.find({"kind": "audit_topup", "year": year, "month": month, "active": True}, {"_id": 0, "settle_key": 1, "employee_id": 1, "amount": 1}):
        eid = str(s.get("employee_id") or (s.get("settle_key") or "")[4:])
        out[eid] = out.get(eid, 0.0) + float(s.get("amount") or 0)
    return out


async def month_ledger(year: int, month: int, force: bool = False) -> dict:
    """Ledger for one closed month — cached (closed months only change when the calc code changes)."""
    key = {"year": year, "month": month}
    if not force:
        c = await db[CACHE].find_one(key, {"_id": 0})
        if c and c.get("computed_at") and datetime.fromisoformat(c["computed_at"]) > datetime.now(timezone.utc) - timedelta(hours=CACHE_TTL_H):
            return c
    from routes.sales_dashboard.incentive import incentive_audit
    audit = await incentive_audit(year=year, month=month, branch=None, min_topup_aed=0.0, employee_id=None, ledger=True)
    rows = audit.get("ledger_rows") or []
    doc = {**key, "label": ib.label(year, month), "rows": rows, "totals": ledger_totals(rows), "computed_at": datetime.now(timezone.utc).isoformat()}
    await db[CACHE].update_one(key, {"$set": doc}, upsert=True)
    return doc


def _months(ct: dict, before: tuple) -> list:
    y, m = LEDGER_FROM
    out = []
    while (y, m) <= (int(ct["year"]), int(ct["month"])) and (y, m) < before:
        out.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


async def applied_doc(year: int, month: int) -> Optional[dict]:
    return await db[ADJ].find_one({"applied_to.year": year, "applied_to.month": month, "active": True}, {"_id": 0})


async def prior_adjustments(year: int, month: int, force: bool = False) -> Optional[dict]:
    """Net difference of every closed month before (year, month) that has not already been applied to an earlier month."""
    ct = await ib.get_closed_through()
    if not ct or ib.is_closed(ct, year, month):
        return None
    applied_here = await applied_doc(year, month)
    if applied_here:
        return {**applied_here, "applied": True}
    months = _months(ct, (year, month))
    if not months:
        return None
    # months already absorbed by an earlier Apply are excluded (no double counting)
    taken: set = set()
    async for a in db[ADJ].find({"active": True}, {"_id": 0, "months": 1}):
        taken.update((int(x["year"]), int(x["month"])) for x in a.get("months") or [])
    months = [ym for ym in months if ym not in taken]
    if not months:
        return None
    ledgers = await asyncio.gather(*[month_ledger(y, m, force) for y, m in months])
    by_emp: dict = {}
    for lg in ledgers:
        for r in lg["rows"]:
            if abs(r["difference"]) < 0.5:
                continue
            e = by_emp.setdefault(r["employee_id"], {"employee_id": r["employee_id"], "name": r["name"], "branch": r["branch"], "amount": 0.0, "paid_total": 0.0, "now_total": 0.0, "breakdown": []})
            e["amount"] = round(e["amount"] + r["difference"], 2)
            e["paid_total"] = round(e["paid_total"] + r["paid_total"], 2)
            e["now_total"] = round(e["now_total"] + r["now_total"], 2)
            e["branch"] = r["branch"] or e["branch"]
            e["breakdown"].append({"year": lg["year"], "month": lg["month"], "label": lg["label"], "difference": r["difference"]})
    rows = sorted([e for e in by_emp.values() if abs(e["amount"]) >= 0.5], key=lambda x: -abs(x["amount"]))
    return {
        "applied": False, "applied_to": {"year": year, "month": month, "label": ib.label(year, month)},
        "months": [{"year": y, "month": m, "label": ib.label(y, m)} for y, m in months],
        "rows": rows,
        "total": round(sum(r["amount"] for r in rows), 2),
        "due_total": round(sum(r["amount"] for r in rows if r["amount"] > 0), 2),
        "overpaid_total": round(sum(-r["amount"] for r in rows if r["amount"] < 0), 2),
        "computed_at": min((lg["computed_at"] for lg in ledgers), default=None),
    }


async def apply_adjustments(year: int, month: int, actor: dict) -> dict:
    cur = await prior_adjustments(year, month)
    if not cur:
        raise ValueError("Nothing to apply — no closed-month differences are pending for this month.")
    if cur.get("applied"):
        raise ValueError(f"Already applied on {cur.get('applied_at', '')[:10]} by {cur.get('applied_by_name') or cur.get('applied_by')}.")
    doc = {
        "adjustment_id": str(uuid.uuid4()), "active": True,
        "applied_to": cur["applied_to"], "months": cur["months"], "rows": cur["rows"],
        "total": cur["total"], "due_total": cur["due_total"], "overpaid_total": cur["overpaid_total"],
        "applied_by": str(actor.get("employee_id") or ""), "applied_by_name": actor.get("name"),
        "applied_at": datetime.now(timezone.utc).isoformat(),
    }
    await db[ADJ].insert_one(dict(doc))
    return {**doc, "applied": True}


async def undo_adjustments(year: int, month: int, actor: dict) -> dict:
    a = await applied_doc(year, month)
    if not a:
        raise ValueError("No applied adjustment for this month.")
    await db[ADJ].update_one({"adjustment_id": a["adjustment_id"]}, {"$set": {"active": False, "undone_by": str(actor.get("employee_id") or ""), "undone_by_name": actor.get("name"), "undone_at": datetime.now(timezone.utc).isoformat()}})
    return {"ok": True}
