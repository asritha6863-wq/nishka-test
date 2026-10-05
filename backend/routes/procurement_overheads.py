"""pt.323 — Monthly overheads (Salary · Incentive · Rent · extra heads) per store and company-wide, shown next to the approved
procurement spend as 'Total month cost'. Finance edits; a month locks after the 10th of the following month; SuperAdmin can unlock for 24 h."""
import re
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes.procurement_budget import _r2, approved_spend, current_month

router = APIRouter(prefix="/api/procurement/overheads", tags=["procurement-overheads"])
COL = "proc_overheads"
UAE = timedelta(hours=4)
BUILTIN_HEADS = [{"key": "salary", "label": "Salary", "builtin": True}, {"key": "incentive", "label": "Incentive", "builtin": True}, {"key": "rent", "label": "Rent", "builtin": True}]
EDITOR_IDS = {"107", "007"}
LOCK_DAY = 10            # a month locks from the 11th of the following month
UNLOCK_HOURS = 24
MAX_EXTRA_HEADS = 10
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
KEY_RE = re.compile(r"^x_[a-z0-9_]{1,40}$")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class HeadIn(BaseModel):
    key: str
    label: str


class OverheadsIn(BaseModel):
    month: str
    company: Dict[str, Optional[float]] = {}
    by_store: Dict[str, Dict[str, Optional[float]]] = {}
    heads: List[HeadIn] = []
    note: Optional[str] = None


class UnlockIn(BaseModel):
    month: str
    relock: bool = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse(s) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _ddmm(s) -> str:
    d = _parse(s)
    return (d + UAE).strftime("%d/%m/%Y") if d else ""


def month_label(month: str) -> str:
    return f"{MONTHS[int(month[5:7]) - 1]} {month[:4]}"


def prev_month(month: str) -> str:
    y, m = int(month[:4]), int(month[5:7])
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def can_edit(actor: dict, caps: dict) -> bool:
    eid = str(actor.get("employee_id") or "")
    return eid in EDITOR_IDS or (actor.get("role") or "").lower() == "superadmin" or bool((caps.get("own") or {}).get("finance"))


def can_unlock(actor: dict) -> bool:
    return (actor.get("role") or "").lower() == "superadmin"


def lock_deadline(month: str) -> date:
    y, m = int(month[:4]), int(month[5:7])
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return date(ny, nm, LOCK_DAY)


def lock_state(month: str, doc: Optional[dict]) -> dict:
    now = _now()
    deadline = lock_deadline(month)
    past = (now + UAE).date() > deadline
    unlock = (doc or {}).get("unlock") or {}
    until = _parse(unlock.get("until"))
    open_now = bool(until and until > now)
    return {"locked": past and not open_now, "past_deadline": past, "closes_on": deadline.isoformat(), "closes_ddmm": deadline.strftime("%d/%m/%Y"),
            "unlocked_until": until.isoformat() if open_now else None, "unlocked_by": unlock.get("by_name") if open_now else None}


async def active_stores() -> list:
    out = set()
    async for b in db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "branch_id": 1, "name": 1}):
        key = b.get("branch_id") or b.get("name")
        if key:
            out.add(str(key).upper())
    return sorted(out)


async def payroll_suggestion(y: int, m: int, label: str) -> dict:
    run = await db.payroll_runs.find_one({"year": y, "month": m, "status": "coo_approved"}, {"_id": 0, "run_id": 1, "total_gross": 1, "coo_approved_at": 1})
    if not run:
        other = await db.payroll_runs.find_one({"year": y, "month": m}, {"_id": 0, "status": 1})
        note = (f"Payroll run for {label} is '{other['status']}' — Salary auto-fills once the COO approves it" if other
                else f"No payroll run for {label} yet — type the salary total or run Payroll first")
        return {"available": False, "company": None, "by_store": {}, "note": note}
    by_store = {}
    async for r in db.payslips.aggregate([{"$match": {"run_id": run["run_id"]}}, {"$group": {"_id": {"$toUpper": {"$ifNull": ["$branch_id", "HO"]}}, "v": {"$sum": "$gross_salary"}}}]):
        by_store[r["_id"] or "HO"] = _r2(r["v"])
    return {"available": True, "company": _r2(run.get("total_gross")), "by_store": by_store, "note": f"COO-approved payroll run for {label} · gross salaries · {_ddmm(run.get('coo_approved_at'))}"}


async def incentive_suggestion(y: int, m: int, label: str) -> dict:
    by_store, total, n = {}, 0.0, 0
    async for r in db.incentive_settlements.aggregate([{"$match": {"year": y, "month": m, "active": True}}, {"$group": {"_id": {"$ifNull": ["$branch_norm", "HO"]}, "v": {"$sum": "$amount"}, "n": {"$sum": 1}}}]):
        by_store[str(r["_id"] or "HO").upper()] = _r2(r["v"])
        total += float(r["v"] or 0)
        n += r["n"]
    if not n:
        return {"available": False, "company": None, "by_store": {}, "note": f"No incentives settled for {label} yet"}
    return {"available": True, "company": _r2(total), "by_store": by_store, "note": f"{n} settled incentive payment(s) for {label} (payouts + audit top-ups)"}


def _clean(values: Optional[dict], keys: set, where: str) -> dict:
    out = {}
    for k, v in (values or {}).items():
        if k not in keys:
            raise HTTPException(status_code=400, detail=f"Unknown head '{k}' ({where})")
        if v in (None, ""):
            continue
        f = _r2(v)
        if f < 0:
            raise HTTPException(status_code=400, detail=f"Amounts must be ≥ 0 ({where} · {k})")
        out[k] = f
    return out


def _compute(doc: dict, heads: list, stores: list) -> dict:
    company, by_store = doc.get("company") or {}, doc.get("by_store") or {}
    stores_sum = {h["key"]: _r2(sum(float((by_store.get(s) or {}).get(h["key"]) or 0) for s in stores)) for h in heads}
    effective = {h["key"]: _r2(company[h["key"]]) if company.get(h["key"]) is not None else stores_sum[h["key"]] for h in heads}
    return {"effective": effective, "stores_sum": stores_sum, "overheads_total": _r2(sum(effective.values())),
            "store_totals": {s: _r2(sum(float(v or 0) for v in (by_store.get(s) or {}).values())) for s in stores}}


def _diff(old: dict, new: dict, heads: list) -> list:
    labels = {h["key"]: h["label"] for h in heads}
    fmt = lambda v: "—" if v is None else f"{float(v):,.2f}"  # noqa: E731
    out = []
    for key, label in labels.items():
        a, b = (old.get("company") or {}).get(key), (new.get("company") or {}).get(key)
        if a != b:
            out.append(f"Company · {label}: {fmt(a)} → {fmt(b)}")
    stores = sorted(set(old.get("by_store") or {}) | set(new.get("by_store") or {}))
    for s in stores:
        for key, label in labels.items():
            a, b = ((old.get("by_store") or {}).get(s) or {}).get(key), ((new.get("by_store") or {}).get(s) or {}).get(key)
            if a != b:
                out.append(f"{s} · {label}: {fmt(a)} → {fmt(b)}")
    old_heads, new_heads = {h["key"]: h["label"] for h in old.get("heads") or []}, {h["key"]: h["label"] for h in new.get("heads") or []}
    out += [f"Head added: {new_heads[k]}" for k in new_heads if k not in old_heads]
    out += [f"Head removed: {old_heads[k]}" for k in old_heads if k not in new_heads]
    return out


async def _ctx(request: Request):
    from routes.procurement import _ctx as ctx
    actor, settings, caps = await ctx(request)
    if not (caps["finance"] or caps["procurement"] or caps["admin"] or caps["budget"] or caps["operations"]):
        raise HTTPException(status_code=403, detail="Finance, procurement and approvers can see overheads")
    return actor, settings, caps


def _heads_of(doc: dict) -> list:
    return BUILTIN_HEADS + [{"key": h["key"], "label": h["label"], "builtin": False} for h in (doc.get("heads") or [])]


async def month_cost(month: str) -> dict:
    doc = await db[COL].find_one({"month": month}, {"_id": 0}) or {}
    heads = _heads_of(doc)
    stores = sorted(set(await active_stores()) | set((doc.get("by_store") or {}).keys()))
    calc = _compute(doc, heads, stores)
    proc_total = await approved_spend(month)
    return {"doc": doc, "heads": heads, "stores": stores, **calc, "procurement_total": proc_total, "total_month_cost": _r2(proc_total + calc["overheads_total"])}


@router.get("")
async def get_overheads(request: Request, month: Optional[str] = None):
    actor, settings, caps = await _ctx(request)
    month = month if month and MONTH_RE.match(month) else current_month()
    cur, prev = await month_cost(month), await month_cost(prev_month(month))
    doc, label = cur.pop("doc"), month_label(month)
    prev.pop("doc")
    y, m = int(month[:4]), int(month[5:7])
    return {"month": month, "label": label, **cur, "company": doc.get("company") or {}, "by_store": doc.get("by_store") or {},
            "prev": {"month": prev_month(month), "label": month_label(prev_month(month)), "overheads_total": prev["overheads_total"], "procurement_total": prev["procurement_total"], "total_month_cost": prev["total_month_cost"]},
            "suggestions": {"salary": await payroll_suggestion(y, m, label), "incentive": await incentive_suggestion(y, m, label)},
            "lock": lock_state(month, doc), "can_edit": can_edit(actor, caps), "can_unlock": can_unlock(actor),
            "updated": {"at": doc.get("updated_at"), "by": (doc.get("updated_by") or {}).get("employee_id"), "by_name": (doc.get("updated_by") or {}).get("name")},
            "note": doc.get("note"), "history": list(reversed((doc.get("history") or [])[-8:])),
            "rule": f"Finance (Tharique, Javeed, Finance approvers) enters overheads · a month locks after the {LOCK_DAY}th of the following month · only the SuperAdmin can unlock it (for {UNLOCK_HOURS} h)"}


@router.put("")
async def put_overheads(body: OverheadsIn, request: Request):
    from routes.procurement import _audit, _who
    actor, settings, caps = await _ctx(request)
    if not can_edit(actor, caps):
        raise HTTPException(status_code=403, detail="Only Finance (Tharique, Javeed, Finance approvers) or the SuperAdmin can enter overheads")
    if not MONTH_RE.match(body.month or ""):
        raise HTTPException(status_code=400, detail="Month must be YYYY-MM")
    label = month_label(body.month)
    doc = await db[COL].find_one({"month": body.month}, {"_id": 0}) or {}
    lk = lock_state(body.month, doc)
    if lk["locked"]:
        raise HTTPException(status_code=423, detail=f"{label} is locked (closed on {lk['closes_ddmm']}) — ask the SuperAdmin to unlock it")
    extra, seen = [], {h["key"] for h in BUILTIN_HEADS}
    for h in body.heads[:MAX_EXTRA_HEADS]:
        key, lbl = (h.key or "").strip().lower(), (h.label or "").strip()[:40]
        if not KEY_RE.match(key) or not lbl:
            raise HTTPException(status_code=400, detail=f"Invalid extra head '{h.label}'")
        if key in seen or lbl.lower() in {x["label"].lower() for x in BUILTIN_HEADS}:
            raise HTTPException(status_code=400, detail=f"Head '{lbl}' already exists")
        seen.add(key)
        extra.append({"key": key, "label": lbl})
    heads = BUILTIN_HEADS + [{**h, "builtin": False} for h in extra]
    keys = {h["key"] for h in heads}
    stores = set(await active_stores()) | set((doc.get("by_store") or {}).keys())
    company = _clean(body.company, keys, "company")
    by_store = {}
    for br, vals in (body.by_store or {}).items():
        b = str(br).strip().upper()
        if b not in stores:
            raise HTTPException(status_code=400, detail=f"Unknown store '{br}'")
        c = _clean(vals, keys, b)
        if c:
            by_store[b] = c
    new = {"company": company, "by_store": by_store, "heads": extra}
    changes = _diff(doc, new, heads)
    now = _now().isoformat()
    note = (body.note or "").strip()[:300] or None
    hist = {"at": now, "by": _who(actor), "summary": ("; ".join(changes[:8]) + (f" … +{len(changes) - 8} more" if len(changes) > 8 else "")) or "no value changes", "note": note}
    await db[COL].update_one({"month": body.month}, {"$set": {"month": body.month, **new, "note": note, "updated_at": now, "updated_by": _who(actor)},
                                                     "$push": {"history": {"$each": [hist], "$slice": -50}}}, upsert=True)
    await _audit(actor, "overheads_updated", "overheads", body.month, number=label, note=hist["summary"] + (f" — {note}" if note else ""))
    return await get_overheads(request, body.month)


@router.post("/unlock")
async def unlock_overheads(body: UnlockIn, request: Request):
    from routes.procurement import _audit, _who
    actor, settings, caps = await _ctx(request)
    if not can_unlock(actor):
        raise HTTPException(status_code=403, detail="Only the SuperAdmin can unlock a closed month")
    if not MONTH_RE.match(body.month or ""):
        raise HTTPException(status_code=400, detail="Month must be YYYY-MM")
    label, now = month_label(body.month), _now()
    if body.relock:
        await db[COL].update_one({"month": body.month}, {"$unset": {"unlock": ""}, "$setOnInsert": {"month": body.month}}, upsert=True)
        await _audit(actor, "overheads_relocked", "overheads", body.month, number=label, note=f"{label} locked again")
    else:
        until = now + timedelta(hours=UNLOCK_HOURS)
        who = _who(actor)
        await db[COL].update_one({"month": body.month}, {"$set": {"unlock": {"by": who["employee_id"], "by_name": who["name"], "at": now.isoformat(), "until": until.isoformat()}}, "$setOnInsert": {"month": body.month}}, upsert=True)
        await _audit(actor, "overheads_unlocked", "overheads", body.month, number=label, note=f"{label} unlocked for {UNLOCK_HOURS} h (until {(until + UAE).strftime('%d/%m/%Y %H:%M')} UAE)")
    return await get_overheads(request, body.month)
