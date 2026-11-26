"""pt.595 — Mistake fines. Every mistake-type helpdesk ticket (JewelStep data issue, payment-mode correction, VAT / invoice
correction … — the same tickets as the Mistakes report) counts against the staff member picked on it. The first N (3) are free
warnings for good — not per month. From the next one a fine applies (owner: AED 50, going up each time — every knob is in the
portal settings), deducted from that month's incentive; whatever the incentive cannot cover carries to the next month.
Recorded mistakes from before the fines started still use up warnings but are never fined. Admins / HR / 007 can waive a single
mistake (it then never counts). Every Monday morning each store head gets an e-mail with last week's mistakes in the store.
pt.605 — the Finance Cash / Card tickets count too; mistakes count from 27/11/2026; the same wrong Cash / Card entry raised as an IT
and a Finance ticket counts once; every mistake → WhatsApp + app message to the staff member (n of 3 allowed, no amounts, no
period); the store report goes on Tuesday 10:00 (mail + WhatsApp); a store-wise / employee-wise fines report."""
import io
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from database import db
from helpers.branch_scope import normalize_branch

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/mistake-fines", tags=["Mistake fines"])
SETTINGS = "mistake_fine_settings"
LOG = "mistake_weekly_log"
UAE = timedelta(hours=4)
SKIP_STATUS = ["rejected", "cancelled"]
DEFAULTS = {"enabled": True, "free_warnings": 3, "mode": "increasing", "first_fine": 50.0, "step": 50.0, "max_fine": 0.0,
            "count_from": "2026-11-27", "fines_from": "2026-11-27",
            "weekly_email": True, "weekly_hour_uae": 10, "weekly_send_when_zero": True,
            "weekly_to_store": True, "summary_ids": ["007", "019", "113", "107"], "summary_hour_uae": 10,   # pt.596 — all stores together: Javeed, Mansoor, Shan, Tharique
            "alert_staff": True, "alert_head": True, "alert_from": "2026-11-27"}
FINE_KINDS = ("fine", "no_confirm")
EDITORS = {"superadmin", "coo", "md", "chairman", "hr"}
SAME_WINDOW = timedelta(hours=24)   # pt.605 — an IT + a Finance Cash / Card ticket for the same person this close = one mistake


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _uae_day(d: datetime) -> str:
    return (d + UAE).strftime("%Y-%m-%d")


def _ddmm(d: datetime) -> str:
    return (d + UAE).strftime("%d/%m/%Y")


async def get_settings() -> dict:
    doc = await db[SETTINGS].find_one({"key": "main"}, {"_id": 0}) or {}
    out = {**DEFAULTS, **{k: v for k, v in doc.items() if k in DEFAULTS}}
    out["updated_at"], out["updated_by_name"], out["weekly_last_week"] = doc.get("updated_at"), doc.get("updated_by_name"), doc.get("weekly_last_week")
    out["summary_last_week"] = doc.get("summary_last_week")
    return out


def fine_for(k: int, s: dict) -> float:
    """The k-th fine (1 = first fine after the free warnings)."""
    amt = float(s["first_fine"]) + (float(s["step"]) * (k - 1) if s["mode"] == "increasing" else 0.0)
    return round(min(amt, float(s["max_fine"])) if float(s.get("max_fine") or 0) > 0 else amt, 2)


def policy_text(s: dict) -> str:
    n = int(s["free_warnings"])
    seq = ", ".join(f"AED {fine_for(k, s):g}" for k in (1, 2, 3)) + (" …" if s["mode"] == "increasing" else "")
    return f"The first {n} mistakes are warnings (waived, for good — not per month). From mistake {n + 1}: {seq if s['mode'] == 'increasing' else 'AED ' + format(fine_for(1, s), 'g') + ' each'}, deducted from that month's incentive; anything the incentive cannot cover carries to the next month."


async def _actor(request: Request) -> dict:
    from helpers.session_auth import current_actor
    a = dict(current_actor(request) or {})
    if not a.get("employee_id"):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return a


async def can_edit(actor: dict) -> bool:
    from helpers.session_auth import actor_rank
    return actor_rank(actor) >= 1000 or bool(actor.get("is_admin")) or str(actor.get("employee_id")) == "007" or str(actor.get("role") or "").lower() in EDITORS


# ───────────────────────── the ledger (computed from the tickets — nothing to keep in sync) ─────────────────────────
async def mistake_tickets(eids: Optional[set] = None) -> dict:
    """{employee_id: [ticket, …] oldest first} — mistake-type tickets that are not rejected / cancelled. QA tickets only ever count for QA accounts."""
    from routes.ticket_mistakes import mistake_types
    types = await mistake_types()
    tests = {u["employee_id"] async for u in db.users.find({"is_test_account": True}, {"_id": 0, "employee_id": 1})}
    q = {"type_code": {"$in": list(types)}, "status": {"$nin": SKIP_STATUS}, "is_test": {"$in": [True, False, None]}}
    proj = {"_id": 0, "ticket_id": 1, "title": 1, "type_code": 1, "type_name": 1, "status": 1, "store_id": 1, "created_at": 1, "created_by": 1, "for_employee": 1, "is_test": 1, "fine_waiver": 1,
            "payment_correction.invoice_no": 1}
    out = {}
    async for t in db.tickets.find(q, proj).sort("created_at", 1):
        fe = t.get("for_employee") or {}
        who = str(fe.get("employee_id") or (t.get("created_by") if t.get("type_code") == "ITH017" else "") or "")
        if not who or (eids is not None and who not in eids) or (t.get("is_test") and who not in tests):
            continue
        t["_store"] = normalize_branch(fe.get("store_id") or t.get("store_id") or "")
        t["_type"] = types.get(t.get("type_code"), t.get("type_name") or t.get("type_code"))
        out.setdefault(who, []).append(t)
    return out


def _same_cash_card(t: dict, at: datetime, earlier: list) -> Optional[dict]:
    """pt.605 — the counted IT / Finance Cash / Card ticket this one repeats (other department, same invoice or within 24 h), if any."""
    from routes.tickets import CASH_CARD_CODES
    code = str(t.get("type_code") or "")
    if code not in CASH_CARD_CODES:
        return None
    inv = str((t.get("payment_correction") or {}).get("invoice_no") or "").strip().upper()
    for p in earlier:
        if p["paired"] or p["code"][:3] == code[:3]:
            continue
        if (inv and p["inv"] and inv == p["inv"]) or abs(at - p["at"]) <= SAME_WINDOW:
            return p
    return None


def classify(tickets: list, s: dict) -> list:
    """One entry per mistake, oldest first: warning / fine / before_fines / waived / not_counted / same_mistake."""
    from routes.tickets import CASH_CARD_CODES
    count_from, fines_from = str(s.get("count_from") or ""), str(s.get("fines_from") or "")
    n = fined = 0
    out, cash_card = [], []
    for t in tickets:
        at = _utc(t.get("created_at")) or _now()
        day = _uae_day(at)
        e = {"ticket_id": t["ticket_id"], "ref": t["ticket_id"], "type": t["_type"], "title": t.get("title") or "", "store": t["_store"], "at": at.isoformat(), "date": _ddmm(at),
             "month": day[:7], "kind": "", "n": None, "amount": 0.0, "name": (t.get("for_employee") or {}).get("name") or t.get("created_by_name") or ""}
        same = None if t.get("fine_waiver") or (count_from and day < count_from) else _same_cash_card(t, at, cash_card)
        if t.get("fine_waiver"):
            e.update(kind="waived", waiver=t["fine_waiver"])
        elif count_from and day < count_from:
            e["kind"] = "not_counted"
        elif same:
            same["paired"] = True
            e.update(kind="same_mistake", same_as=same["ticket_id"])
        else:
            n += 1
            e["n"] = n
            if n <= int(s["free_warnings"]):
                e["kind"] = "warning"
            elif not s.get("enabled") or (fines_from and day < fines_from):
                e["kind"] = "before_fines"
            else:
                fined += 1
                e.update(kind="fine", amount=fine_for(fined, s))
            if str(t.get("type_code") or "") in CASH_CARD_CODES:
                cash_card.append({"ticket_id": t["ticket_id"], "code": str(t.get("type_code") or ""), "at": at, "paired": False,
                                  "inv": str((t.get("payment_correction") or {}).get("invoice_no") or "").strip().upper()})
        out.append(e)
    return out


async def confirm_fine_entries(eids: Optional[set] = None) -> dict:
    """pt.596 — fines for not confirming a finished ticket (store manager / store head), from ticket_store_confirm."""
    from routes.ticket_store_confirm import FINES
    tests = {u["employee_id"] async for u in db.users.find({"is_test_account": True}, {"_id": 0, "employee_id": 1})}
    out = {}
    async for d in db[FINES].find({"employee_id": {"$in": list(eids)}} if eids is not None else {}, {"_id": 0}).sort("at", 1):
        if d.get("is_test") and d["employee_id"] not in tests:
            continue
        at = _utc(d.get("at")) or _now()
        e = {"ticket_id": d["ticket_id"], "ref": d["fine_id"], "type": "Did not confirm a finished ticket", "title": d.get("title") or "", "store": d.get("store") or "", "at": at.isoformat(),
             "date": _ddmm(at), "month": _uae_day(at)[:7], "kind": "waived" if d.get("waiver") else "no_confirm", "n": None, "amount": 0.0 if d.get("waiver") else float(d.get("amount") or 0),
             "name": d.get("name") or "", "role": d.get("role") or ""}
        if d.get("waiver"):
            e["waiver"] = d["waiver"]
        out.setdefault(d["employee_id"], []).append(e)
    return out


async def ledger(eids: Optional[set] = None, s: Optional[dict] = None) -> dict:
    """{employee_id: entries oldest first} — mistakes (warnings / fines) + fines for not confirming tickets."""
    s = s or await get_settings()
    out = {eid: classify(ts, s) for eid, ts in (await mistake_tickets(eids)).items()}
    for eid, es in (await confirm_fine_entries(eids)).items():
        out[eid] = sorted(out.get(eid, []) + es, key=lambda e: e["at"])
    return out


def status_of(entries: list, s: dict, month: str = "") -> dict:
    counted = [e for e in entries if e["n"]]
    used = min(len(counted), int(s["free_warnings"]))
    fines = [e for e in entries if e["kind"] in FINE_KINDS]
    mfines = [e for e in fines if e["kind"] == "fine"]
    return {"mistakes": len(counted), "warnings_used": used, "warnings_left": int(s["free_warnings"]) - used, "fines_total": round(sum(e["amount"] for e in fines), 2),
            "confirm_fines": round(sum(e["amount"] for e in fines if e["kind"] == "no_confirm"), 2),
            "month_mistakes": sum(1 for e in counted if e["month"] == month) if month else 0,
            "month_fines": round(sum(e["amount"] for e in fines if e["month"] == month), 2) if month else 0.0,
            "next_fine": fine_for(len(mfines) + 1, s) if len(counted) >= int(s["free_warnings"]) and s.get("enabled") else 0.0}


async def incentive_of(eid: str, month: str) -> float:
    """What the staff member pockets that month (direct sales incentive, 0 when not eligible)."""
    from routes.sales_dashboard.dashboard import get_dashboard_v2
    y, m = (int(x) for x in month.split("-"))
    try:
        b = await get_dashboard_v2(employee_id=eid, period="month", year=y, month=m, from_date=None, to_date=None, branch=None, article_type=None)
    except HTTPException:
        return 0.0
    inc = ((b or {}).get("my_data") or {}).get("incentive") or {}
    if inc.get("eligible") is False:
        return 0.0
    return round(float(inc.get("direct_to_staff", inc.get("total_incentive", 0)) or 0), 2)


def _months(a: str, b: str) -> list:
    y, m = (int(x) for x in a.split("-"))
    out = []
    while f"{y:04d}-{m:02d}" <= b:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


async def balance(eid: str, entries: list, month: str, incentive_now: Optional[float] = None) -> dict:
    """Fines due in `month` (its own + carried in) against that month's incentive → deducted, carried out, net.
    incentive_now: the month's incentive when the caller already has it (the incentive slip / payout sheet)."""
    fines = {}
    for e in entries:
        if e["kind"] in FINE_KINDS and e["month"] <= month:
            fines[e["month"]] = fines.get(e["month"], 0.0) + e["amount"]
    out = {"month": month, "fines": round(fines.get(month, 0.0), 2), "carried_in": 0.0, "due": 0.0, "incentive": None, "deducted": 0.0, "carried_out": 0.0, "net": None}
    if not fines:
        return out
    carry = 0.0
    for m in _months(min(fines), month):
        due = round(fines.get(m, 0.0) + carry, 2)
        if m == month:
            out["carried_in"], out["due"] = round(carry, 2), due
        if due <= 0:
            continue
        inc = round(float(incentive_now), 2) if (m == month and incentive_now is not None) else await incentive_of(eid, m)
        ded = round(min(due, max(inc, 0.0)), 2)
        carry = round(due - ded, 2)
        if m == month:
            out.update(incentive=inc, deducted=ded, carried_out=carry, net=round(inc - ded, 2))
    return out


def _this_month() -> str:
    return (_now() + UAE).strftime("%Y-%m")


def _month_arg(year: Optional[int], month: Optional[int]) -> str:
    if not year or not month:
        return _this_month()
    if not (1 <= int(month) <= 12):
        raise HTTPException(status_code=400, detail="Month must be 1–12")
    return f"{int(year):04d}-{int(month):02d}"


# ───────────────────────── API ─────────────────────────
class SettingsIn(BaseModel):
    enabled: Optional[bool] = None
    free_warnings: Optional[int] = None
    mode: Optional[str] = None
    first_fine: Optional[float] = None
    step: Optional[float] = None
    max_fine: Optional[float] = None
    count_from: Optional[str] = None
    fines_from: Optional[str] = None
    weekly_email: Optional[bool] = None
    weekly_hour_uae: Optional[int] = None
    weekly_send_when_zero: Optional[bool] = None
    weekly_to_store: Optional[bool] = None
    summary_ids: Optional[list] = None
    summary_hour_uae: Optional[int] = None
    alert_staff: Optional[bool] = None
    alert_head: Optional[bool] = None
    alert_from: Optional[str] = None


@router.get("/settings")
async def read_settings(request: Request):
    actor = await _actor(request)
    s = await get_settings()
    names = {u["employee_id"]: u.get("name") or u["employee_id"] async for u in db.users.find({"employee_id": {"$in": list(s["summary_ids"])}}, {"_id": 0, "employee_id": 1, "name": 1})}
    return {**s, "policy": policy_text(s), "can_edit": await can_edit(actor), "summary_people": [{"employee_id": x, "name": names.get(x, x)} for x in s["summary_ids"]]}


@router.put("/settings")
async def save_settings(body: SettingsIn, request: Request):
    actor = await _actor(request)
    if not await can_edit(actor):
        raise HTTPException(status_code=403, detail="Only admins, HR and the COO can change the fine settings")
    upd = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k in ("count_from", "fines_from")}
    if "free_warnings" in upd and not (0 <= int(upd["free_warnings"]) <= 20):
        raise HTTPException(status_code=400, detail="Free warnings must be 0–20")
    if "mode" in upd and upd["mode"] not in ("flat", "increasing"):
        raise HTTPException(status_code=400, detail="Fine type must be 'flat' or 'increasing'")
    for k in ("first_fine", "step", "max_fine"):
        if k in upd and not (0 <= float(upd[k]) <= 10000):
            raise HTTPException(status_code=400, detail="Amounts must be between 0 and 10,000 AED")
    for k in ("count_from", "fines_from", "alert_from"):
        if upd.get(k):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(upd[k])):
                raise HTTPException(status_code=400, detail="Dates must look like 2026-11-24")
        elif k in upd:
            upd[k] = None
    for k in ("weekly_hour_uae", "summary_hour_uae"):
        if k in upd and not (6 <= int(upd[k]) <= 20):
            raise HTTPException(status_code=400, detail="The weekly e-mail hours must be 06–20")
    if "summary_ids" in upd:
        ids = list(dict.fromkeys(str(x).strip() for x in upd["summary_ids"] or [] if str(x).strip()))[:15]
        found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})}
        if set(ids) - found:
            raise HTTPException(status_code=400, detail=f"Not an active employee: {', '.join(sorted(set(ids) - found))}")
        upd["summary_ids"] = ids
    upd.update(updated_at=_now().isoformat(), updated_by=actor["employee_id"], updated_by_name=actor.get("name") or actor["employee_id"])
    await db[SETTINGS].update_one({"key": "main"}, {"$set": upd, "$setOnInsert": {"key": "main"}}, upsert=True)
    s = await get_settings()
    return {"success": True, "message": "Fine settings saved", **s, "policy": policy_text(s)}


@router.get("/me")
async def my_fines(request: Request, year: Optional[int] = None, month: Optional[int] = None, employee_id: str = ""):
    """The signed-in person's warnings, fines and this month's deduction (leaders in scope may pass employee_id)."""
    actor = await _actor(request)
    eid = str(actor["employee_id"])
    if employee_id and employee_id != eid:
        await _check_scope(actor, employee_id)
        eid = employee_id
    mon = _month_arg(year, month)
    s = await get_settings()
    entries = (await ledger({eid}, s)).get(eid, [])
    return {"employee_id": eid, "month": mon, "policy": policy_text(s), "free_warnings": int(s["free_warnings"]), **status_of(entries, s, mon),
            "balance": await balance(eid, entries, mon), "entries": list(reversed(entries))[:60]}


async def _scope(actor: dict) -> dict:
    from routes.ticket_mistakes import _scope as mistakes_scope
    return await mistakes_scope(actor)


async def _check_scope(actor: dict, eid: str) -> None:
    sc = await _scope(actor)
    if sc["all"]:
        return
    if sc["as"] == "team":
        if eid not in set(sc.get("team") or []):
            raise HTTPException(status_code=403, detail="Not in your team")
        return
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "branch_id": 1}) or {}
    if normalize_branch(u.get("branch_id") or "") not in set(sc["stores"]):
        raise HTTPException(status_code=403, detail="Not in your store")


async def fine_status_for(eids: set, month: str = "") -> dict:
    """{employee_id: status} without incentive look-ups (used by the Mistakes report)."""
    s = await get_settings()
    return {eid: status_of(es, s, month or _this_month()) for eid, es in (await ledger(eids, s)).items()}


async def fine_balances(month: str, known: dict, eids: Optional[set] = None) -> dict:
    """{employee_id: balance} for everyone with fines due in `month` — used by the incentive slip and the payout sheet."""
    s = await get_settings()
    out = {}
    for eid, entries in (await ledger(eids, s)).items():
        if not any(e["kind"] in FINE_KINDS and e["month"] <= month for e in entries):
            continue
        b = await balance(eid, entries, month, known.get(eid))
        if b["due"] > 0:
            out[eid] = b
    return out


async def month_rows(actor: dict, mon: str, store: str = "") -> list:
    sc = await _scope(actor)
    s = await get_settings()
    led = await ledger(None, s)
    names = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": list(led)}}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "designation": 1})}
    want = normalize_branch(store) if store else ""
    rows = []
    for eid, entries in led.items():
        u = names.get(eid) or {}
        home = normalize_branch(u.get("branch_id") or (entries[-1]["store"] if entries else ""))
        if not sc["all"] and (eid not in set(sc.get("team") or []) if sc["as"] == "team" else home not in set(sc["stores"])):
            continue
        if want and home != want:
            continue
        st = status_of(entries, s, mon)
        bal = await balance(eid, entries, mon)
        if not (st["month_mistakes"] or bal["due"] or any(e["month"] == mon for e in entries)):
            continue
        rows.append({"employee_id": eid, "name": u.get("name") or eid, "designation": u.get("designation") or "", "store": home, **st, **{f"b_{k}": v for k, v in bal.items() if k != "month"},
                     "month_entries": [e for e in entries if e["month"] == mon]})
    return sorted(rows, key=lambda r: (-r["b_due"], -r["month_mistakes"], r["name"]))


@router.get("/month")
async def fines_month(request: Request, year: Optional[int] = None, month: Optional[int] = None, store: str = ""):
    actor = await _actor(request)
    mon = _month_arg(year, month)
    rows = await month_rows(actor, mon, store)
    s = await get_settings()
    return {"month": mon, "policy": policy_text(s), "can_edit": await can_edit(actor), "rows": rows,
            "totals": {"fines": round(sum(r["b_fines"] for r in rows), 2), "deducted": round(sum(r["b_deducted"] for r in rows), 2), "carried_out": round(sum(r["b_carried_out"] for r in rows), 2)}}


@router.get("/month.xlsx")
async def fines_month_xlsx(request: Request, year: Optional[int] = None, month: Optional[int] = None, store: str = ""):
    import openpyxl
    actor = await _actor(request)
    mon = _month_arg(year, month)
    rows = await month_rows(actor, mon, store)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Fines {mon}"
    ws.append(["Employee ID", "Name", "Store", "Mistakes this month", "Mistakes in total", "Warnings used", "Fines this month (AED)", "Carried in (AED)", "Due (AED)",
               "Incentive (AED)", "Deducted (AED)", "Carried to next month (AED)", "Net incentive (AED)", "Tickets"])
    for r in rows:
        ws.append([r["employee_id"], r["name"], r["store"], r["month_mistakes"], r["mistakes"], r["warnings_used"], r["b_fines"], r["b_carried_in"], r["b_due"],
                   r["b_incentive"], r["b_deducted"], r["b_carried_out"], r["b_net"], ", ".join(f"{e['ticket_id']} ({e['kind']}{' ' + format(e['amount'], 'g') if e['amount'] else ''})" for e in r["month_entries"])])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="mistake-fines-{mon}.xlsx"'})


class WaiveIn(BaseModel):
    reason: str


# ───────────────────────── pt.605 — fines report: store-wise and employee-wise, over a range of months ─────────────────────────
async def series(eid: str, entries: list, upto: str) -> dict:
    """{month: {fines, due, incentive, deducted, carried_out}} from the first fine month to `upto` — one pass (balance() per month repeats it)."""
    fines = {}
    for e in entries:
        if e["kind"] in FINE_KINDS and e["month"] <= upto:
            fines[e["month"]] = fines.get(e["month"], 0.0) + e["amount"]
    out, carry = {}, 0.0
    for m in _months(min(fines), upto) if fines else []:
        due = round(fines.get(m, 0.0) + carry, 2)
        inc = await incentive_of(eid, m) if due > 0 else 0.0
        ded = round(min(due, max(inc, 0.0)), 2)
        carry = round(due - ded, 2)
        out[m] = {"fines": round(fines.get(m, 0.0), 2), "due": due, "incentive": inc, "deducted": ded, "carried_out": carry}
    return out


def _mon(v: str, dflt: str) -> str:
    v = (v or "").strip()[:7]
    if not v:
        return dflt
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", v):
        raise HTTPException(status_code=400, detail="Months look like 2026-11")
    return v


async def report_data(actor: dict, from_month: str = "", to_month: str = "", store: str = "") -> dict:
    sc = await _scope(actor)
    s = await get_settings()
    tm = _mon(to_month, _this_month())
    fm = _mon(from_month, str(s.get("count_from") or "")[:7] or tm)
    if fm > tm:
        raise HTTPException(status_code=400, detail="'From' must not be after 'To'")
    led = await ledger(None, s)
    me_test = bool((await db.users.find_one({"employee_id": actor["employee_id"]}, {"_id": 0, "is_test_account": 1}) or {}).get("is_test_account"))
    names = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": list(led)}}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "designation": 1, "is_test_account": 1})}
    want = normalize_branch(store) if store else ""
    emps, detail, stores_seen = [], [], set()
    for eid, entries in led.items():
        u = names.get(eid) or {}
        if u.get("is_test_account") and not me_test:
            continue
        home = normalize_branch(u.get("branch_id") or (entries[-1]["store"] if entries else ""))
        if not sc["all"] and (eid not in set(sc.get("team") or []) if sc["as"] == "team" else home not in set(sc["stores"])):
            continue
        rng = [e for e in entries if fm <= e["month"] <= tm and e["kind"] not in ("not_counted", "same_mistake")]
        if not rng:
            continue
        stores_seen.add(home)
        if want and home != want:
            continue
        fines = [e for e in rng if e["kind"] in FINE_KINDS]
        ser = await series(eid, entries, tm) if fines or any(e["kind"] in FINE_KINDS and e["month"] < fm for e in entries) else {}
        emps.append({"employee_id": eid, "name": u.get("name") or eid, "designation": u.get("designation") or "", "store": home,
                     "mistakes": sum(1 for e in rng if e["n"]), "warnings": sum(1 for e in rng if e["kind"] == "warning"), "fines_count": len(fines),
                     "fines": round(sum(e["amount"] for e in fines), 2), "collected": round(sum(v["deducted"] for m, v in ser.items() if fm <= m <= tm), 2),
                     "outstanding": (ser.get(tm) or {}).get("carried_out", 0.0), "waived": sum(1 for e in rng if e["kind"] == "waived")})
        detail += [{"date": e["date"], "at": e["at"], "ticket_id": e["ticket_id"], "type": e["type"], "employee_id": eid, "name": u.get("name") or eid, "store": home,
                    "kind": e["kind"], "amount": e["amount"], "month": e["month"]} for e in fines]
    by = {}
    for r in emps:
        b = by.setdefault(r["store"], {"store": r["store"], "people": 0, "people_fined": 0, "mistakes": 0, "fines_count": 0, "fines": 0.0, "collected": 0.0, "outstanding": 0.0})
        b["people"] += 1
        b["people_fined"] += 1 if r["fines_count"] else 0
        for k in ("mistakes", "fines_count", "fines", "collected", "outstanding"):
            b[k] = round(b[k] + r[k], 2)
    tot = {k: round(sum(r[k] for r in emps), 2) for k in ("mistakes", "fines_count", "fines", "collected", "outstanding")}
    if sc["all"]:
        stores_seen |= {normalize_branch(b["branch_id"]) async for b in db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "branch_id": 1})} - {"HO"}
    elif sc["as"] != "team":
        stores_seen |= set(sc["stores"])
    return {"from_month": fm, "to_month": tm, "store": want, "stores": sorted(x for x in stores_seen if x), "totals": tot,
            "by_store": sorted(by.values(), key=lambda b: (-b["fines"], -b["mistakes"], b["store"])),
            "by_employee": sorted(emps, key=lambda r: (-r["fines"], -r["mistakes"], r["name"])), "detail": sorted(detail, key=lambda d: d["at"], reverse=True)}


@router.get("/report")
async def fines_report(request: Request, from_month: str = "", to_month: str = "", store: str = ""):
    return await report_data(await _actor(request), from_month, to_month, store)


@router.get("/report.xlsx")
async def fines_report_xlsx(request: Request, from_month: str = "", to_month: str = "", store: str = ""):
    import openpyxl
    from openpyxl.styles import Font
    d = await report_data(await _actor(request), from_month, to_month, store)
    wb = openpyxl.Workbook()
    sheets = [("Store-wise", ["Store", "Staff with mistakes", "Staff fined", "Mistakes", "Fines", "Fines (AED)", "Taken from incentives (AED)", "Still to recover (AED)"],
               [[b["store"], b["people"], b["people_fined"], b["mistakes"], b["fines_count"], b["fines"], b["collected"], b["outstanding"]] for b in d["by_store"]]),
              ("Employee-wise", ["Employee ID", "Name", "Designation", "Store", "Mistakes", "Within allowed", "Fines", "Fines (AED)", "Taken from incentives (AED)", "Still to recover (AED)", "Waived"],
               [[r["employee_id"], r["name"], r["designation"], r["store"], r["mistakes"], r["warnings"], r["fines_count"], r["fines"], r["collected"], r["outstanding"], r["waived"]] for r in d["by_employee"]]),
              ("Every fine", ["Date", "Ticket", "Type", "Employee ID", "Name", "Store", "What", "Amount (AED)"],
               [[x["date"], x["ticket_id"], x["type"], x["employee_id"], x["name"], x["store"], "Did not confirm a ticket" if x["kind"] == "no_confirm" else "Mistake fine", x["amount"]] for x in d["detail"]])]
    for i, (title, head, rows) in enumerate(sheets):
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = title
        ws.append(head)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(r)
        t = d["totals"]
        if title == "Store-wise":
            ws.append(["Total", sum(b["people"] for b in d["by_store"]), sum(b["people_fined"] for b in d["by_store"]), t["mistakes"], t["fines_count"], t["fines"], t["collected"], t["outstanding"]])
            for c in ws[ws.max_row]:
                c.font = Font(bold=True)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = f"fines-report-{d['from_month']}-to-{d['to_month']}{'-' + d['store'] if d['store'] else ''}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/waive/{ticket_id}")
async def waive(ticket_id: str, body: WaiveIn, request: Request):
    actor = await _actor(request)
    if not await can_edit(actor):
        raise HTTPException(status_code=403, detail="Only admins, HR and the COO can waive a mistake")
    reason = (body.reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(status_code=400, detail="Give a short reason")
    rec = {"by": actor["employee_id"], "by_name": actor.get("name") or actor["employee_id"], "at": _now().isoformat(), "reason": reason[:300]}
    if ticket_id.startswith("NCF-"):   # pt.596 — a fine for not confirming a ticket
        from routes.ticket_store_confirm import FINES
        d = await db[FINES].find_one_and_update({"fine_id": ticket_id}, {"$set": {"waiver": rec}})
        if not d:
            raise HTTPException(status_code=404, detail="Fine not found")
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": d["ticket_id"], "action": "confirm_fine_waived", "performed_by": rec["by"], "performed_by_name": rec["by_name"],
                                             "details": f"Not-confirmed fine for {d.get('name')} waived: {rec['reason']}", "created_at": _now()})
        return {"success": True, "message": f"Fine for {d.get('name')} on {d['ticket_id']} waived"}
    r = await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"fine_waiver": rec}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Ticket not found")
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "mistake_waived", "performed_by": rec["by"], "performed_by_name": rec["by_name"],
                                         "details": f"Mistake waived — it no longer counts for warnings or fines: {rec['reason']}", "created_at": _now()})
    return {"success": True, "message": f"{ticket_id} waived — it no longer counts"}


@router.post("/unwaive/{ticket_id}")
async def unwaive(ticket_id: str, request: Request):
    actor = await _actor(request)
    if not await can_edit(actor):
        raise HTTPException(status_code=403, detail="Only admins, HR and the COO can undo a waiver")
    if ticket_id.startswith("NCF-"):
        from routes.ticket_store_confirm import FINES
        d = await db[FINES].find_one_and_update({"fine_id": ticket_id}, {"$unset": {"waiver": ""}})
        if not d:
            raise HTTPException(status_code=404, detail="Fine not found")
        return {"success": True, "message": f"Fine for {d.get('name')} on {d['ticket_id']} counts again"}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$unset": {"fine_waiver": ""}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "mistake_unwaived", "performed_by": actor["employee_id"],
                                         "performed_by_name": actor.get("name") or actor["employee_id"], "details": "Waiver removed — the mistake counts again", "created_at": _now()})
    return {"success": True, "message": f"{ticket_id} counts again"}


# ───────────────────────── weekly: each store (store mailbox + store head) Tuesday 10:00 (pt.605), all stores together Monday 10:00 ─────────────────────────
def _esc(v) -> str:
    return str(v if v is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _last_week(now: datetime) -> tuple:
    u = now + UAE
    mon = (u - timedelta(days=u.weekday() + 7)).replace(hour=0, minute=0, second=0, microsecond=0)
    return mon - UAE, mon + timedelta(days=7) - UAE, f"{(mon + timedelta(days=3)).isocalendar()[0]}-W{(mon + timedelta(days=3)).isocalendar()[1]:02d}"


def _weeks(start: datetime, n: int = 8) -> list:
    """[(start, end, 'dd/mm')] oldest first, the last one = last week."""
    return [(start - timedelta(days=7 * i), start - timedelta(days=7 * (i - 1)), _ddmm(start - timedelta(days=7 * i))[:5]) for i in range(n - 1, -1, -1)]


def _trend_html(counts: list, labels: list, title: str) -> str:
    """8 vertical bars (table cells — works in Outlook / Gmail); last week is the dark one."""
    mx = max(counts or [0]) or 1
    bars = "".join(f"<td valign='bottom' align='center' style='padding:0 4px;border-bottom:1px solid #CBD5E1'><div style='font-size:11px;font-weight:700;color:#334155'>{c}</div>"
                   f"<table cellpadding='0' cellspacing='0' style='margin:0 auto'><tr><td width='24' height='{max(2, round(c / mx * 64))}' bgcolor='{'#C04365' if i == len(counts) - 1 else '#F4A7BB'}' "
                   f"style='font-size:0;line-height:0'>&nbsp;</td></tr></table></td>" for i, c in enumerate(counts))
    labs = "".join(f"<td align='center' style='font-size:10px;color:#64748B;padding:3px 2px 0'>{_esc(x)}</td>" for x in labels)
    return (f"<p style='font-weight:700;margin:16px 0 6px;color:#1F2937;font-size:13.5px'>{_esc(title)}</p>"
            f"<table cellpadding='0' cellspacing='0' style='border-collapse:collapse'><tr style='height:86px'>{bars}</tr><tr>{labs}</tr></table>")


def _store_body(store: str, rows: list, by_type: dict, start: datetime, end: datetime, month_fines: float, trend: list, labels: list, level: str = "h2") -> str:
    total = sum(r["week"] for r in rows)
    head = (f"<{level} style='color:#C04365;margin:0 0 4px'>{_esc(store)} · {total} mistake{'s' if total != 1 else ''} last week</{level}>"
            f"<p style='color:#475569;margin:0 0 14px'>{_ddmm(start)} – {_ddmm(end - timedelta(seconds=1))} · fines this month so far: <b>AED {month_fines:g}</b></p>")
    if not rows:
        body = "<p style='font-size:15px;color:#047857;font-weight:700'>No mistakes in this store last week — well done to the team.</p>"
    else:
        tr = "".join(f"<tr><td style='padding:7px 10px'>{_esc(r['name'])} <span style='color:#94A3B8'>({_esc(r['employee_id'])})</span></td><td style='padding:7px 10px;text-align:center;font-weight:800'>{r['week']}</td>"
                     f"<td style='padding:7px 10px;text-align:center'>{r['mistakes']}</td><td style='padding:7px 10px;text-align:center;color:{'#B91C1C' if r['warnings_left'] == 0 else '#92400E'}'>{r['warnings_left']}</td>"
                     f"<td style='padding:7px 10px;text-align:right;font-weight:700;color:{'#B91C1C' if r['week_fines'] else '#64748B'}'>{'AED ' + format(r['week_fines'], 'g') if r['week_fines'] else '—'}</td></tr>" for r in rows)
        body = ("<table style='border-collapse:collapse;width:100%;font-size:14px;border:1px solid #E2E8F0'><tr style='background:#FDF2F5;color:#9F1239'>"
                "<th style='padding:7px 10px;text-align:left'>Staff</th><th style='padding:7px 10px'>Last week</th><th style='padding:7px 10px'>All time</th><th style='padding:7px 10px'>Warnings left</th>"
                f"<th style='padding:7px 10px;text-align:right'>Fines last week</th></tr>{tr}</table>"
                + "<p style='margin:12px 0 0;font-size:13px;color:#334155'><b>By type:</b> " + " · ".join(f"{_esc(k)} × {v}" for k, v in sorted(by_type.items(), key=lambda kv: -kv[1])) + "</p>")
    return head + body + _trend_html(trend, labels, f"{store} — mistakes in the last 8 weeks")


def _wrap(inner: str, s: dict) -> str:
    from routes.ticket_escalation import _app_url
    return ("<div style='font-family:Segoe UI,Arial,sans-serif;max-width:700px'>" + inner
            + f"<p style='margin:16px 0 0;font-size:12.5px;color:#64748B'>{_esc(policy_text(s))}</p>"
            + f"<p style='margin:12px 0 0'><a href='{_app_url()}/tickets/mistakes' style='color:#C04365;font-weight:700'>Open the Mistakes report</a></p>"
            + "<p style='color:#94A3B8;font-size:12px;margin-top:14px'>Nishka One · weekly mistakes report</p></div>")


async def _store_boxes(now: datetime, s: dict) -> tuple:
    start, end, week = _last_week(now)
    weeks = _weeks(start)
    led = await ledger(None, s)
    stores, this_month = {}, (_now() + UAE).strftime("%Y-%m")
    for eid, entries in led.items():
        st = status_of(entries, s)
        for e in entries:
            at = _utc(e["at"])
            if not at or not (e["n"] or e["kind"] == "no_confirm"):
                continue
            box = stores.setdefault(e["store"], {"people": {}, "types": {}, "month_fines": 0.0, "trend": [0] * len(weeks)})
            if e["kind"] in FINE_KINDS and e["month"] == this_month:
                box["month_fines"] += e["amount"]
            if not e["n"]:
                continue
            for i, (a, b, _l) in enumerate(weeks):
                if a <= at < b:
                    box["trend"][i] += 1
            if start <= at < end:
                p = box["people"].setdefault(eid, {"employee_id": eid, "name": e.get("name") or eid, "week": 0, "week_fines": 0.0, "mistakes": st["mistakes"], "warnings_left": st["warnings_left"]})
                p["week"] += 1
                p["week_fines"] = round(p["week_fines"] + e["amount"], 2)
                box["types"][e["type"]] = box["types"].get(e["type"], 0) + 1
    return start, end, week, weeks, stores


async def weekly_preview(now: Optional[datetime] = None, only_store: str = "") -> list:
    from helpers.email_settings import official_email
    from routes.ticket_store_confirm import get_settings as confirm_settings
    now = now or _now()
    s = await get_settings()
    mailboxes = (await confirm_settings()).get("store_emails") or {}
    start, end, week, weeks, stores = await _store_boxes(now, s)
    labels = [x[2] for x in weeks]
    out = []
    async for b in db.branches.find({"is_active": {"$ne": False}}, {"_id": 0, "branch_id": 1, "director_id": 1}):
        code = normalize_branch(b["branch_id"])
        if code in ("HO", "") or (only_store and code != normalize_branch(only_store)):
            continue
        d = await db.users.find_one({"employee_id": str(b.get("director_id") or "")}, {"_id": 0, "employee_id": 1, "name": 1, "email": 1, "work_email": 1, "is_active": 1}) or {}
        box = stores.get(code) or {"people": {}, "types": {}, "month_fines": 0.0, "trend": [0] * len(weeks)}
        rows = sorted(box["people"].values(), key=lambda r: (-r["week"], r["name"]))
        head_mail = official_email(d) if d.get("is_active") is not False else ""
        mailbox = str(mailboxes.get(code) or mailboxes.get(b["branch_id"]) or "").strip().lower() if s.get("weekly_to_store", True) else ""
        to = list(dict.fromkeys(x for x in (head_mail, mailbox) if x))
        n = sum(r["week"] for r in rows)
        out.append({"store": code, "week": week, "head": d.get("name") or "", "head_id": d.get("employee_id") or "", "to": ", ".join(to), "to_list": to, "store_mailbox": mailbox,
                    "mistakes": n, "rows": rows, "types": box["types"], "month_fines": round(box["month_fines"], 2), "trend": box["trend"], "labels": labels,
                    "subject": f"[Nishka One] {code} · {n} mistake{'s' if n != 1 else ''} last week ({_ddmm(start)}–{_ddmm(end - timedelta(seconds=1))})",
                    "body": _store_body(code, rows, box["types"], start, end, round(box["month_fines"], 2), box["trend"], labels, "h3"),
                    "html": _wrap(_store_body(code, rows, box["types"], start, end, round(box["month_fines"], 2), box["trend"], labels), s)})
    return sorted(out, key=lambda r: r["store"])


async def summary_preview(now: Optional[datetime] = None) -> dict:
    """One e-mail with every store, each in its own section — for Javeed, Mansoor, Shan, Tharique (settings: summary_ids)."""
    s = await get_settings()
    now = now or _now()
    stores = await weekly_preview(now)
    start, end, _ = _last_week(now)
    total = sum(r["mistakes"] for r in stores)
    labels = stores[0]["labels"] if stores else []
    overall = [sum(r["trend"][i] for r in stores) for i in range(len(labels))]
    grid = "".join(f"<tr><td style='padding:5px 8px;font-weight:700'>{_esc(r['store'])}</td>" + "".join(
        f"<td style='padding:5px 6px;text-align:center;{'background:#FDE2E7;font-weight:800;' if i == len(labels) - 1 else ''}color:{'#B91C1C' if c else '#94A3B8'}'>{c}</td>" for i, c in enumerate(r["trend"]))
        + f"<td style='padding:5px 8px;text-align:right'>AED {r['month_fines']:g}</td></tr>" for r in stores)
    table = ("<table style='border-collapse:collapse;width:100%;font-size:13px;border:1px solid #E2E8F0;margin-top:8px'><tr style='background:#FDF2F5;color:#9F1239'><th style='padding:5px 8px;text-align:left'>Store</th>"
             + "".join(f"<th style='padding:5px 6px'>{_esc(x)}</th>" for x in labels) + "<th style='padding:5px 8px;text-align:right'>Fines this month</th></tr>" + grid + "</table>")
    inner = (f"<h2 style='color:#C04365;margin:0 0 4px'>All stores · {total} mistake{'s' if total != 1 else ''} last week</h2>"
             f"<p style='color:#475569;margin:0 0 6px'>{_ddmm(start)} – {_ddmm(end - timedelta(seconds=1))} · {len(stores)} stores · the dark column is last week</p>"
             + _trend_html(overall, labels, "All stores — mistakes in the last 8 weeks") + table
             + "".join(f"<div style='margin-top:26px;padding-top:14px;border-top:3px solid #F3C3D0'>{r['body']}</div>" for r in stores))
    from helpers.email_settings import official_email
    people = [u async for u in db.users.find({"employee_id": {"$in": list(s["summary_ids"])}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "email": 1, "work_email": 1})]
    return {"subject": f"[Nishka One] All stores · {total} mistake{'s' if total != 1 else ''} last week ({_ddmm(start)}–{_ddmm(end - timedelta(seconds=1))})", "html": _wrap(inner, s),
            "mistakes": total, "to": [{"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "email": official_email(u)} for u in people]}


async def _monday_claim(s: dict, now: datetime, hour_key: str, last_key: str, week: str, weekday: int = 0) -> Optional[str]:
    u = now + UAE
    if not s["weekly_email"]:
        return "weekly e-mail switched off"
    if u.weekday() != weekday or u.hour < int(s[hour_key]):
        return f"not {'Tuesday' if weekday == 1 else 'Monday'} {int(s[hour_key]):02d}:00 yet"
    await db[SETTINGS].update_one({"key": "main"}, {"$setOnInsert": {"key": "main"}}, upsert=True)
    claim = await db[SETTINGS].update_one({"key": "main", last_key: {"$ne": week}}, {"$set": {last_key: week}})
    return None if claim.modified_count else "already sent this week"


def _mail_status(r: dict) -> str:
    return "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason')}"


def head_week_text(p: dict) -> str:
    """pt.605 — the WhatsApp beside the Tuesday e-mail: the store's count and who."""
    rng = p["subject"].rsplit("(", 1)[-1].rstrip(")")
    if not p["mistakes"]:
        return f"📋 Mistakes last week · {p['store']} · {rng} | No mistakes in the store last week — well done to the team."
    who = ", ".join(f"{(r['name'] or r['employee_id']).split(' ')[0].title()} {r['week']}" for r in p["rows"][:12])
    return f"📋 Mistakes last week · {p['store']} · {rng} | {p['mistakes']} mistake{'s' if p['mistakes'] != 1 else ''}: {who}. The full report is in your e-mail."


async def run_mistakes_weekly(force: bool = False, dry_run: bool = False, requested_by: str = "", only_store: str = "", to_override: str = "") -> dict:
    """pt.605 — Tuesday from weekly_hour_uae (10:00, once per ISO week) — one e-mail per store to the store mailbox + the store head,
    and a WhatsApp + app message to the store head."""
    from routes.email_service import send_email
    from routes.ticket_escalation import _ping
    now = _now()
    s = await get_settings()
    _, _, week = _last_week(now)
    if not force:
        why = await _monday_claim(s, now, "weekly_hour_uae", "weekly_last_week", week, weekday=1)
        if why:
            return {"skipped": True, "reason": why}
    out = []
    for p in await weekly_preview(now, only_store):
        row = {k: p[k] for k in ("store", "head", "to", "store_mailbox", "mistakes", "month_fines")}
        to = [to_override] if to_override else p["to_list"]
        quiet = not p["mistakes"] and not s["weekly_send_when_zero"] and not to_override
        if not to:
            row["status"] = "skipped — no store mailbox and the store head has no official e-mail"
        elif quiet:
            row["status"] = "skipped — no mistakes"
        elif dry_run:
            row["status"] = "would send"
        else:
            row["status"] = _mail_status(await send_email(to, p["subject"], p["html"]))
        if to_override or quiet or not p["head_id"]:
            row["whatsapp"] = "—"
        elif dry_run:
            row["whatsapp"] = "would send"
        else:
            wa = head_week_text(p)
            row["whatsapp"] = (await _ping(p["head_id"], f"Mistakes last week · {p['store']}", wa, wa, "mistakes_weekly", f"mistakes-{week}-{p['store']}", reference_type="mistakes_weekly")).get("whatsapp")
        row["to"] = ", ".join(to)
        out.append(row)
    if not dry_run:
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "week": week, "kind": "stores", "at": now.isoformat(), "by": requested_by or "scheduler", "rows": out})
    return {"week": week, "dry_run": dry_run, "sent": sum(1 for r in out if r["status"] in ("sent", "suppressed")), "rows": out}


async def run_mistakes_summary(force: bool = False, dry_run: bool = False, requested_by: str = "", to_override: str = "") -> dict:
    """Monday from summary_hour_uae (10:00) — every store together, a separate e-mail to each person in summary_ids."""
    from routes.email_service import send_email
    now = _now()
    s = await get_settings()
    _, _, week = _last_week(now)
    if not force:
        why = await _monday_claim(s, now, "summary_hour_uae", "summary_last_week", week)
        if why:
            return {"skipped": True, "reason": why}
    p = await summary_preview(now)
    people = [{"employee_id": "me", "name": "you", "email": to_override}] if to_override else p["to"]
    out = []
    for x in people:
        row = {"employee_id": x["employee_id"], "name": x["name"], "to": x["email"] or ""}
        if not x["email"]:
            row["status"] = "skipped — no official e-mail"
        elif dry_run:
            row["status"] = "would send"
        else:
            row["status"] = _mail_status(await send_email([x["email"]], p["subject"], p["html"]))
        out.append(row)
    if not dry_run:
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "week": week, "kind": "summary", "at": now.isoformat(), "by": requested_by or "scheduler", "rows": out})
    return {"week": week, "dry_run": dry_run, "mistakes": p["mistakes"], "sent": sum(1 for r in out if r["status"] in ("sent", "suppressed")), "rows": out}


class WeeklyIn(BaseModel):
    dry_run: bool = True
    store: Optional[str] = ""
    to_me: bool = False
    summary: bool = False


@router.post("/weekly/run-now")
async def weekly_run_now(body: WeeklyIn, request: Request):
    """Preview (dry run) or send now. `to_me` sends it to the person pressing it instead. `summary` = the all-stores e-mail."""
    from helpers.email_settings import official_email
    actor = await _actor(request)
    if not await can_edit(actor):
        raise HTTPException(status_code=403, detail="Only admins, HR and the COO can send the Monday e-mail")
    me = ""
    if body.to_me:
        u = await db.users.find_one({"employee_id": actor["employee_id"]}, {"_id": 0, "email": 1, "work_email": 1}) or {}
        me = official_email(u) or u.get("email") or ""
        if not me:
            raise HTTPException(status_code=400, detail="You have no e-mail on your employee record")
    if body.summary:
        return await run_mistakes_summary(force=True, dry_run=body.dry_run, requested_by=actor["employee_id"], to_override=me)
    return await run_mistakes_weekly(force=True, dry_run=body.dry_run, requested_by=actor["employee_id"], only_store=body.store or "", to_override=me)


@router.get("/weekly/preview/{store}")
async def weekly_preview_html(store: str, request: Request):
    from fastapi.responses import HTMLResponse
    actor = await _actor(request)
    if not await can_edit(actor):
        raise HTTPException(status_code=403, detail="Only admins, HR and the COO can preview the Monday e-mail")
    if store.upper() == "_ALL":
        return HTMLResponse((await summary_preview())["html"])
    rows = await weekly_preview(only_store=store)
    if not rows:
        raise HTTPException(status_code=404, detail="Unknown store")
    return HTMLResponse(rows[0]["html"])


# ───────────────────────── pt.596 — a message on every mistake: soft for the salesperson, the real numbers for the store head ─────────────────────────
def _nth(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def staff_text(e: dict, s: dict) -> str:
    """pt.605 (owner 26/11/2026) — every mistake: how many of the allowed mistakes are used. No amounts, no 'fine', no time period."""
    free, n = int(s["free_warnings"]), int(e["n"] or 0)
    lead = f"Nishka One · Mistake noted | {e['type']} on {e['date']} ({e['ticket_id']})."
    if n < free:
        left = free - n
        return f"{lead} This is your {_nth(n)} of {free} allowed mistakes — {left} left. Please take extra care."
    if n == free:
        return (f"{lead} This is your {_nth(n)} mistake — you have now used all {free} allowed mistakes. "
                "From the next one, mistakes will be adjusted against your incentive. Please take extra care.")
    if e["kind"] == "fine":
        return f"{lead} You have already used all {free} allowed mistakes, so this one will be adjusted against your incentive. Please take extra care."
    return f"{lead} You have already used all {free} allowed mistakes. Please take extra care."


def head_text(e: dict, st: dict, s: dict) -> str:
    what = {"warning": f"Warning {e['n']} of {int(s['free_warnings'])} — no fine yet", "fine": f"Fine AED {e['amount']:g} — taken from the incentive",
            "before_fines": "Recorded before fines started — no fine", "not_counted": "Not counted"}.get(e["kind"], e["kind"])
    nxt = f" The next mistake costs AED {st['next_fine']:g}." if st["warnings_left"] == 0 and st["next_fine"] else ""
    return (f"⚠️ Mistake · {e['store']} | {e.get('name') or ''} — {e['type']} ({e['ticket_id']}, {e['date']}). "
            f"Mistake #{e['n']} overall. {what}.{nxt}")


async def run_mistake_alerts(dry_run: bool = False, only_ticket: str = "") -> dict:
    """Hourly: every mistake ticket that got through its approvals (from alert_from) → WhatsApp + app message to the staff member
    (n of the allowed mistakes, no amounts) and WhatsApp + bell to the store head (warning / fine / next fine). Claimed once per ticket."""
    from routes.ticket_escalation import _ping
    from routes.ticket_mistakes import mistake_types
    s = await get_settings()
    if not (s["alert_staff"] or s["alert_head"]):
        return {"skipped": True, "reason": "mistake messages switched off", "sent": 0}
    since = _utc(f"{s['alert_from'] or '2026-11-27'}T00:00:00+04:00")
    q = {"type_code": {"$in": list(await mistake_types())}, "status": {"$nin": SKIP_STATUS + ["pending_approval"]}, "mistake_alert": {"$exists": False},
         "created_at": {"$gte": since}, "is_test": {"$in": [True, False, None]}}
    if only_ticket:
        q["ticket_id"] = only_ticket
    out, now = [], _now()
    async for t in db.tickets.find(q, {"_id": 0, "ticket_id": 1, "type_code": 1, "created_by": 1, "for_employee": 1, "store_id": 1, "is_test": 1, "fine_waiver": 1}).sort("created_at", 1).limit(200):
        who = str((t.get("for_employee") or {}).get("employee_id") or (t.get("created_by") if t.get("type_code") == "ITH017" else "") or "")
        if dry_run:
            out.append({"ticket_id": t["ticket_id"], "employee_id": who, "action": "would_send"})
            continue
        if not await db.tickets.find_one_and_update({"ticket_id": t["ticket_id"], "mistake_alert": {"$exists": False}}, {"$set": {"mistake_alert": {"at": now.isoformat(), "state": "sending"}}}):
            continue
        rec = {"at": now.isoformat(), "state": "done", "employee_id": who}
        entries = (await ledger({who}, s)).get(who, []) if who else []
        e = next((x for x in entries if x["ref"] == t["ticket_id"]), None)
        if not e or not e["n"] or t.get("fine_waiver"):
            rec.update(state="skipped", reason="same mistake as " + e["same_as"] if e and e.get("same_as") else "no person / not counted / waived")
        else:
            st = status_of(entries, s)
            rec.update(n=e["n"], kind=e["kind"])
            if s["alert_staff"]:
                txt = staff_text(e, s)
                r = await _ping(who, f"Mistake noted · {e['type']}", txt, txt, "mistake_alert", t["ticket_id"])
                rec["staff"] = r.get("whatsapp")
            head = str((await db.branches.find_one({"branch_id": normalize_branch(t.get("store_id") or e["store"])}, {"_id": 0, "director_id": 1}) or {}).get("director_id") or "")
            if s["alert_head"] and head and head != who:
                r = await _ping(head, f"Mistake · {e.get('name') or who} · {e['type']}", head_text(e, st, s), head_text(e, st, s), "mistake_alert", t["ticket_id"])
                rec["head"] = {"employee_id": head, "whatsapp": r.get("whatsapp")}
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"mistake_alert": rec}})
        out.append({"ticket_id": t["ticket_id"], **rec})
    return {"sent": sum(1 for r in out if r.get("state") == "done"), "dry_run": dry_run, "results": out}
