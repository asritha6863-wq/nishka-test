"""pt.488 — Monthly upload checklist: is each report that feeds the dashboards fresh, stale, missing or the wrong export?
Sales files (Gold / Diamond / Silver), daily stock (per store), the POS scheme Installment Report and the targets
(store Target sheet + staff GP targets). Read-only; scoped to the caller's stores for the per-store rows."""
from helpers.resp_cache import cached  # pt.571
import asyncio
import calendar
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from database import db
from helpers.branch_scope import get_user_allowed_branches, normalize_branch
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api/upload-checklist", tags=["upload-checklist"])

SCHEME_STALE_DAYS = 7
_KIND_LABEL = {"gold": "Gold", "diamond": "Diamond", "silver": "Silver"}
_RANK = {"wrong": 4, "missing": 3, "partial": 2, "stale": 1, "ok": 0, "not_due": -1}


def _dm(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}"


def _worst(statuses: List[str]) -> str:
    return max(statuses, key=lambda s: _RANK.get(s, 0)) if statuses else "ok"


def _days(d0: date, d1: date) -> List[str]:
    out, d = [], d0
    while d <= d1:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def _window(year: int, month: int, today: date) -> tuple:
    """(first day, last DUE day) — today's files are only due tomorrow, so the window ends yesterday."""
    first = date(year, month, 1)
    last = min(date(year, month, calendar.monthrange(year, month)[1]), today - timedelta(days=1))
    return first, last


def _gap_status(missing: List[str], last_due: date) -> str:
    if not missing:
        return "ok"
    return "stale" if missing == [last_due.isoformat()] else "missing"


async def _sales_item(first: date, last: date) -> dict:
    from routes.excel_upload import SALES_COLLECTION, SILVER_TYPES, _KIND_EXPR
    if last < first:
        return {"key": "sales", "label": "Sales files", "status": "not_due", "detail": "Nothing due yet this month", "rows": []}
    present: Dict[str, set] = {k: set() for k in _KIND_LABEL}
    async for g in db[SALES_COLLECTION].aggregate([
        {"$match": {"date": {"$gte": first.isoformat(), "$lte": last.isoformat()}, "is_return": {"$ne": True}}},
        {"$group": {"_id": {"d": "$date", "k": _KIND_EXPR}}},
    ]):
        present.setdefault(g["_id"]["k"], set()).add(g["_id"]["d"])
    since = (first - timedelta(days=60)).isoformat()
    silver_used = bool(present["silver"]) or bool(await db[SALES_COLLECTION].find_one(
        {"date": {"$gte": since, "$lt": first.isoformat()}, "$or": [{"article_type": {"$in": list(SILVER_TYPES)}}, {"branch": {"$regex": "^SILVER"}}]}, {"_id": 1}))
    due = _days(first, last)
    rows = []
    for k, lab in _KIND_LABEL.items():
        if k == "silver" and not silver_used:
            continue
        missing = [d for d in due if d not in present[k]]
        st = _gap_status(missing, last)
        lastd = max(present[k]) if present[k] else None
        rows.append({"name": lab, "status": st, "last_date": lastd, "missing_days": missing,
                     "detail": ("Up to date" if st == "ok" else f"{len(missing)} day{'s' if len(missing) != 1 else ''} not uploaded: "
                                + ", ".join(_dm(d) for d in missing[:8]) + (" …" if len(missing) > 8 else ""))
                               + (f" · last {_dm(lastd)}" if lastd and st != "ok" else "")})
    st = _worst([r["status"] for r in rows])
    bad = [r["name"] for r in rows if r["status"] != "ok"]
    return {"key": "sales", "label": "Sales files", "status": st, "rows": rows,
            "detail": "Gold, Diamond and Silver are up to date" if st == "ok" else f"Needs upload: {', '.join(bad)}"}


async def _stock_item(first: date, last: date, scope: Optional[set]) -> dict:
    from routes.sales_dashboard.stock_turn import DAILY_STOCK_COL
    if last < first:
        return {"key": "stock", "label": "Daily stock", "status": "not_due", "detail": "Nothing due yet this month", "rows": []}
    by_branch: Dict[str, Dict[str, list]] = {}
    # pt.571 — the per-product carat total is added up by the database (the product lists were ~2 KB per row over the wire)
    _carat = {"$sum": {"$map": {"input": {"$cond": [{"$isArray": "$products"}, "$products", []]}, "as": "p",
                                "in": {"$convert": {"input": {"$cond": [{"$eq": [{"$type": "$$p"}, "object"]}, "$$p.carat", 0]}, "to": "double", "onError": 0, "onNull": 0}}}}}
    async for s in db[DAILY_STOCK_COL].aggregate([{"$match": {"date": {"$gte": first.isoformat(), "$lte": last.isoformat()}}},
                                                  {"$project": {"_id": 0, "branch": 1, "date": 1, "category": 1, "purchase_amount": 1, "gross_wt": 1, "qty": 1, "carat": _carat}}]):
        br = normalize_branch(s.get("branch") or "")
        if not br or br == "HO" or (scope is not None and br not in scope):
            continue
        e = by_branch.setdefault(br, {"dates": set(), "zero": set()})
        e["dates"].add(s["date"])
        carat = float(s.get("carat") or 0)
        if float(s.get("purchase_amount") or 0) > 0 and not float(s.get("gross_wt") or 0) and not float(s.get("qty") or 0) and not carat:
            e["zero"].add(f"{s['date']}|{s.get('category') or ''}")
    stores = set(by_branch)
    ever = {normalize_branch(b) for b in await db[DAILY_STOCK_COL].distinct("branch") if b}
    async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1}):
        br = normalize_branch(m.get("value") or "")
        if br and br != "HO" and br in ever and (scope is None or br in scope):
            stores.add(br)
    due = _days(first, last)
    rows = []
    for br in sorted(stores):
        e = by_branch.get(br, {"dates": set(), "zero": set()})
        missing = [d for d in due if d not in e["dates"]]
        zero_days = sorted({z.split("|")[0] for z in e["zero"]})
        zero_cats = sorted({z.split("|")[1] for z in e["zero"] if z.split("|")[1]})
        st = "wrong" if zero_days else _gap_status(missing, last)
        lastd = max(e["dates"]) if e["dates"] else None
        if zero_days:
            detail = (f"{len(zero_days)} day{'s' if len(zero_days) != 1 else ''} saved with value but NO weight / pieces ({', '.join(zero_cats[:3])}) — "
                      f"re-upload {', '.join(_dm(d) for d in zero_days[:6])}{' …' if len(zero_days) > 6 else ''}")
        elif missing:
            detail = (f"{len(missing)} day{'s' if len(missing) != 1 else ''} not uploaded: " + ", ".join(_dm(d) for d in missing[:8])
                      + (" …" if len(missing) > 8 else "") + (f" · last {_dm(lastd)}" if lastd else ""))
        else:
            detail = "Up to date"
        rows.append({"name": br, "status": st, "last_date": lastd, "missing_days": missing, "zero_weight_days": zero_days, "detail": detail})
    st = _worst([r["status"] for r in rows]) if rows else "missing"
    bad = [r["name"] for r in rows if r["status"] != "ok"]
    return {"key": "stock", "label": "Daily stock", "status": st, "rows": rows,
            "detail": ("No daily stock uploaded" if not rows else "Every store is up to date" if st == "ok" else f"Check: {', '.join(bad)}")}


async def _scheme_item(year: int, month: int, today: date) -> dict:
    end = min(date(year, month, calendar.monthrange(year, month)[1]), today)
    end_dt = datetime(end.year, end.month, end.day, 23, 59, 59)
    b = await db.scheme_upload_batches.find_one({"uploaded_at": {"$lte": end_dt}}, {"_id": 0, "filename": 1, "uploaded_at": 1, "uploaded_by": 1, "rows": 1,
                                                                                  "filtered_export": 1, "by_status": 1, "report_as_of": 1}, sort=[("uploaded_at", -1)])
    if not b:
        return {"key": "scheme", "label": "Scheme Installment Report", "status": "missing", "detail": "Never uploaded", "rows": []}
    up = b["uploaded_at"].date() if isinstance(b.get("uploaded_at"), datetime) else date.fromisoformat(str(b.get("uploaded_at"))[:10])
    age = (end - up).days
    filtered = bool(b.get("filtered_export")) or {str(k).upper() for k in (b.get("by_status") or {})} == {"OVERDUE"}
    st = "wrong" if filtered else ("stale" if age > SCHEME_STALE_DAYS else "ok")
    when = f"{up.strftime('%d/%m')} · {int(b.get('rows') or 0):,} rows · {b.get('filename') or ''}".strip(" ·")
    detail = (f"Last file is an Overdue-only export ({when}) — upload the FULL Installment Report (all statuses)" if filtered
              else f"Last upload {age} days old ({when}) — upload this week's report" if st == "stale" else f"Uploaded {when}")
    return {"key": "scheme", "label": "Scheme Installment Report", "status": st, "detail": detail, "last_date": up.isoformat(),
            "rows": [{"name": b.get("filename") or "Installment Report", "status": st, "last_date": up.isoformat(), "detail": detail}]}


async def _targets_item(year: int, month: int, scope: Optional[set]) -> dict:
    from routes.target_gap_ops import missing_targets
    sheet: Dict[str, set] = {}
    async for t in db.branch_monthly_targets.find({"year": year, "month": month, "category": {"$ne": "__rollup__"}}, {"_id": 0, "branch": 1, "metric": 1, "product": 1, "amount": 1}):
        if float(t.get("amount") or 0) > 0:
            sheet.setdefault(normalize_branch(t.get("branch") or ""), set()).add(f"{t.get('product')}_{t.get('metric')}")
    missing = await missing_targets(year, month)
    stores = set()
    async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1}):
        br = normalize_branch(m.get("value") or "")
        if br and br != "HO" and (scope is None or br in scope):
            stores.add(br)
    stores |= {b for b in list(sheet) + list(missing) if b and b != "HO" and (scope is None or b in scope)}
    need = {"gold_sales": "Gold sales", "diamond_sales": "Diamond sales", "gold_gp": "Gold GP", "diamond_gp": "Diamond GP"}
    rows = []
    for br in sorted(stores):
        have = sheet.get(br, set())
        gaps = [lab for k, lab in need.items() if k not in have]
        staff_gap = len(missing.get(br, []))
        if not have:
            st, detail = "missing", "Target sheet not uploaded"
        elif gaps:
            st, detail = "partial", f"Target sheet missing: {', '.join(gaps)}"
        else:
            st, detail = "ok", "Target sheet complete"
        if staff_gap:
            st = _worst([st, "missing"])
            detail += f" · {staff_gap} staff without a GP target"
        rows.append({"name": br, "status": st, "detail": detail, "sheet_missing": gaps if have else list(need.values()), "staff_without_gp": staff_gap})
    st = _worst([r["status"] for r in rows]) if rows else "missing"
    bad = [r["name"] for r in rows if r["status"] != "ok"]
    return {"key": "targets", "label": "Targets", "status": st, "rows": rows,
            "detail": "Target sheet and staff GP targets set for every store" if st == "ok" else f"Check: {', '.join(bad)}"}


def can_view(actor: dict) -> bool:
    """Owner's rule (pt.525): only 007 and Super Admin see which files are stale / missing."""
    return str(actor.get("employee_id") or "") == "007" or (actor.get("role") or "").strip().lower() == "superadmin"


@router.get("")
@cached("sales", 300)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def upload_checklist(request: Request, employee_id: str = Query(...), year: Optional[int] = Query(None), month: Optional[int] = Query(None, ge=1, le=12)):
    if not can_view(current_actor(request)):
        raise HTTPException(status_code=403, detail="Only 007 and Super Admin can see the upload checklist")
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    y, m = year or today.year, month or today.month
    allowed = await get_user_allowed_branches(db, employee_id)
    scope = None if allowed is None else {normalize_branch(b) for b in allowed}
    if date(y, m, 1) > today:
        items = [{"key": k, "label": lab, "status": "not_due", "detail": "Month has not started", "rows": []}
                 for k, lab in (("sales", "Sales files"), ("stock", "Daily stock"), ("scheme", "Scheme Installment Report"), ("targets", "Targets"))]
        items[3] = await _targets_item(y, m, scope)
    else:
        first, last = _window(y, m, today)
        items = list(await asyncio.gather(_sales_item(first, last), _stock_item(first, last, scope), _scheme_item(y, m, today), _targets_item(y, m, scope)))  # pt.571 — side by side
    attention = [i["key"] for i in items if i["status"] not in ("ok", "not_due")]
    return {"year": y, "month": m, "label": f"{calendar.month_name[m]} {y}", "today": today.isoformat(), "scope": "all" if scope is None else sorted(scope),
            "items": items, "attention": attention, "all_ok": not attention}
