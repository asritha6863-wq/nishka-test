"""pt.595 — Mistake fines. Every mistake-type helpdesk ticket (JewelStep data issue, payment-mode correction, VAT / invoice
correction … — the same tickets as the Mistakes report) counts against the staff member picked on it. The first N (3) are free
warnings for good — not per month. From the next one a fine applies (owner: AED 50, going up each time — every knob is in the
portal settings), deducted from that month's incentive; whatever the incentive cannot cover carries to the next month.
Recorded mistakes from before the fines started still use up warnings but are never fined. Admins / HR / 007 can waive a single
mistake (it then never counts). Every Monday morning each store head gets an e-mail with last week's mistakes in the store."""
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
            "count_from": None, "fines_from": "2026-11-24",
            "weekly_email": True, "weekly_hour_uae": 9, "weekly_send_when_zero": True}
EDITORS = {"superadmin", "coo", "md", "chairman", "hr"}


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
    proj = {"_id": 0, "ticket_id": 1, "title": 1, "type_code": 1, "type_name": 1, "status": 1, "store_id": 1, "created_at": 1, "created_by": 1, "for_employee": 1, "is_test": 1, "fine_waiver": 1}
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


def classify(tickets: list, s: dict) -> list:
    """One entry per mistake, oldest first: warning / fine / before_fines / waived / not_counted."""
    count_from, fines_from = str(s.get("count_from") or ""), str(s.get("fines_from") or "")
    n = fined = 0
    out = []
    for t in tickets:
        at = _utc(t.get("created_at")) or _now()
        day = _uae_day(at)
        e = {"ticket_id": t["ticket_id"], "type": t["_type"], "title": t.get("title") or "", "store": t["_store"], "at": at.isoformat(), "date": _ddmm(at),
             "month": day[:7], "kind": "", "n": None, "amount": 0.0}
        if t.get("fine_waiver"):
            e.update(kind="waived", waiver=t["fine_waiver"])
        elif count_from and day < count_from:
            e["kind"] = "not_counted"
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
        out.append(e)
    return out


def status_of(entries: list, s: dict, month: str = "") -> dict:
    counted = [e for e in entries if e["n"]]
    used = min(len(counted), int(s["free_warnings"]))
    fines = [e for e in entries if e["kind"] == "fine"]
    return {"mistakes": len(counted), "warnings_used": used, "warnings_left": int(s["free_warnings"]) - used, "fines_total": round(sum(e["amount"] for e in fines), 2),
            "month_mistakes": sum(1 for e in counted if e["month"] == month) if month else 0,
            "month_fines": round(sum(e["amount"] for e in fines if e["month"] == month), 2) if month else 0.0,
            "next_fine": fine_for(len(fines) + 1, s) if len(counted) >= int(s["free_warnings"]) and s.get("enabled") else 0.0}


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


async def balance(eid: str, entries: list, month: str) -> dict:
    """Fines due in `month` (its own + carried in) against that month's incentive → deducted, carried out, net."""
    fines = {}
    for e in entries:
        if e["kind"] == "fine" and e["month"] <= month:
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
        inc = await incentive_of(eid, m)
        ded = round(min(due, inc), 2)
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


@router.get("/settings")
async def read_settings(request: Request):
    actor = await _actor(request)
    s = await get_settings()
    return {**s, "policy": policy_text(s), "can_edit": await can_edit(actor)}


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
    for k in ("count_from", "fines_from"):
        if upd.get(k):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(upd[k])):
                raise HTTPException(status_code=400, detail="Dates must look like 2026-11-24")
        elif k in upd:
            upd[k] = None
    if "weekly_hour_uae" in upd and not (6 <= int(upd["weekly_hour_uae"]) <= 20):
        raise HTTPException(status_code=400, detail="The Monday e-mail hour must be 06–20")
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
    entries = classify((await mistake_tickets({eid})).get(eid, []), s)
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
    return {eid: status_of(classify(ts, s), s, month or _this_month()) for eid, ts in (await mistake_tickets(eids)).items()}


async def month_rows(actor: dict, mon: str, store: str = "") -> list:
    sc = await _scope(actor)
    s = await get_settings()
    led = await mistake_tickets()
    names = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": list(led)}}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "designation": 1})}
    want = normalize_branch(store) if store else ""
    rows = []
    for eid, ts in led.items():
        u = names.get(eid) or {}
        home = normalize_branch(u.get("branch_id") or (ts[-1]["_store"] if ts else ""))
        if not sc["all"] and (eid not in set(sc.get("team") or []) if sc["as"] == "team" else home not in set(sc["stores"])):
            continue
        if want and home != want:
            continue
        entries = classify(ts, s)
        st = status_of(entries, s, mon)
        bal = await balance(eid, entries, mon)
        if not (st["month_mistakes"] or bal["due"]):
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


@router.post("/waive/{ticket_id}")
async def waive(ticket_id: str, body: WaiveIn, request: Request):
    actor = await _actor(request)
    if not await can_edit(actor):
        raise HTTPException(status_code=403, detail="Only admins, HR and the COO can waive a mistake")
    reason = (body.reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(status_code=400, detail="Give a short reason")
    rec = {"by": actor["employee_id"], "by_name": actor.get("name") or actor["employee_id"], "at": _now().isoformat(), "reason": reason[:300]}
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
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$unset": {"fine_waiver": ""}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "mistake_unwaived", "performed_by": actor["employee_id"],
                                         "performed_by_name": actor.get("name") or actor["employee_id"], "details": "Waiver removed — the mistake counts again", "created_at": _now()})
    return {"success": True, "message": f"{ticket_id} counts again"}


# ───────────────────────── Monday e-mail to every store head ─────────────────────────
def _last_week(now: datetime) -> tuple:
    u = now + UAE
    mon = (u - timedelta(days=u.weekday() + 7)).replace(hour=0, minute=0, second=0, microsecond=0)
    return mon - UAE, mon + timedelta(days=7) - UAE, f"{(mon + timedelta(days=3)).isocalendar()[0]}-W{(mon + timedelta(days=3)).isocalendar()[1]:02d}"


def _store_html(store: str, rows: list, by_type: dict, start: datetime, end: datetime, month_fines: float, s: dict) -> str:
    from routes.ticket_escalation import _app_url
    esc = lambda v: str(v if v is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    total = sum(r["week"] for r in rows)
    head = (f"<h2 style='color:#C04365;margin:0 0 4px'>{esc(store)} · {total} mistake{'s' if total != 1 else ''} last week</h2>"
            f"<p style='color:#475569;margin:0 0 14px'>{_ddmm(start)} – {_ddmm(end - timedelta(seconds=1))} · fines this month so far: <b>AED {month_fines:g}</b></p>")
    if not rows:
        body = "<p style='font-size:15px;color:#047857;font-weight:700'>No mistakes in your store last week — well done to the team.</p>"
    else:
        tr = "".join(f"<tr><td style='padding:7px 10px'>{esc(r['name'])} <span style='color:#94A3B8'>({esc(r['employee_id'])})</span></td><td style='padding:7px 10px;text-align:center;font-weight:800'>{r['week']}</td>"
                     f"<td style='padding:7px 10px;text-align:center'>{r['mistakes']}</td><td style='padding:7px 10px;text-align:center;color:{'#B91C1C' if r['warnings_left'] == 0 else '#92400E'}'>{r['warnings_left']}</td>"
                     f"<td style='padding:7px 10px;text-align:right;font-weight:700;color:{'#B91C1C' if r['week_fines'] else '#64748B'}'>{'AED ' + format(r['week_fines'], 'g') if r['week_fines'] else '—'}</td></tr>" for r in rows)
        body = ("<table style='border-collapse:collapse;width:100%;font-size:14px;border:1px solid #E2E8F0'><tr style='background:#FDF2F5;color:#9F1239'>"
                "<th style='padding:7px 10px;text-align:left'>Staff</th><th style='padding:7px 10px'>Last week</th><th style='padding:7px 10px'>All time</th><th style='padding:7px 10px'>Warnings left</th>"
                f"<th style='padding:7px 10px;text-align:right'>Fines last week</th></tr>{tr}</table>"
                + "<p style='margin:12px 0 0;font-size:13px;color:#334155'><b>By type:</b> " + " · ".join(f"{esc(k)} × {v}" for k, v in sorted(by_type.items(), key=lambda kv: -kv[1])) + "</p>")
    return ("<div style='font-family:Segoe UI,Arial,sans-serif;max-width:680px'>" + head + body
            + f"<p style='margin:16px 0 0;font-size:12.5px;color:#64748B'>{esc(policy_text(s))}</p>"
            + f"<p style='margin:12px 0 0'><a href='{_app_url()}/tickets/mistakes' style='color:#C04365;font-weight:700'>Open the Mistakes report</a></p>"
            + "<p style='color:#94A3B8;font-size:12px;margin-top:14px'>Nishka One · every Monday morning</p></div>")


async def weekly_preview(now: Optional[datetime] = None, only_store: str = "") -> list:
    from helpers.email_settings import official_email
    now = now or _now()
    start, end, week = _last_week(now)
    s = await get_settings()
    led = await mistake_tickets()
    stores = {}
    for eid, ts in led.items():
        entries = classify(ts, s)
        st = status_of(entries, s)
        for t, e in zip(ts, entries):
            at = _utc(t.get("created_at"))
            if not e["n"] or not at:
                continue
            box = stores.setdefault(e["store"], {"people": {}, "types": {}, "month_fines": 0.0})
            if e["kind"] == "fine" and e["month"] == (_now() + UAE).strftime("%Y-%m"):
                box["month_fines"] += e["amount"]
            if start <= at < end:
                p = box["people"].setdefault(eid, {"employee_id": eid, "name": (t.get("for_employee") or {}).get("name") or eid, "week": 0, "week_fines": 0.0,
                                                   "mistakes": st["mistakes"], "warnings_left": st["warnings_left"]})
                p["week"] += 1
                p["week_fines"] = round(p["week_fines"] + e["amount"], 2)
                box["types"][e["type"]] = box["types"].get(e["type"], 0) + 1
    out = []
    async for b in db.branches.find({"is_active": {"$ne": False}}, {"_id": 0, "branch_id": 1, "director_id": 1}):
        code = normalize_branch(b["branch_id"])
        if code in ("HO", "") or (only_store and code != normalize_branch(only_store)):
            continue
        d = await db.users.find_one({"employee_id": str(b.get("director_id") or "")}, {"_id": 0, "employee_id": 1, "name": 1, "email": 1, "work_email": 1, "is_active": 1}) or {}
        box = stores.get(code) or {"people": {}, "types": {}, "month_fines": 0.0}
        rows = sorted(box["people"].values(), key=lambda r: (-r["week"], r["name"]))
        out.append({"store": code, "week": week, "head": d.get("name") or "", "head_id": d.get("employee_id") or "", "to": official_email(d) if d.get("is_active") is not False else "",
                    "mistakes": sum(r["week"] for r in rows), "rows": rows, "types": box["types"], "month_fines": round(box["month_fines"], 2),
                    "subject": f"[Nishka One] {code} · {sum(r['week'] for r in rows)} mistake{'s' if sum(r['week'] for r in rows) != 1 else ''} last week ({_ddmm(start)}–{_ddmm(end - timedelta(seconds=1))})",
                    "html": _store_html(code, rows, box["types"], start, end, round(box["month_fines"], 2), s)})
    return out


async def run_mistakes_weekly(force: bool = False, dry_run: bool = False, requested_by: str = "", only_store: str = "", to_override: str = "") -> dict:
    """Monday from weekly_hour_uae (once per ISO week) — one e-mail per store head with last week's mistakes in the store."""
    from routes.email_service import send_email
    now = _now()
    s = await get_settings()
    _, _, week = _last_week(now)
    if not force:
        u = now + UAE
        if not s["weekly_email"]:
            return {"skipped": True, "reason": "weekly e-mail switched off"}
        if u.weekday() != 0 or u.hour < int(s["weekly_hour_uae"]):
            return {"skipped": True, "reason": "not Monday morning yet"}
        await db[SETTINGS].update_one({"key": "main"}, {"$setOnInsert": {"key": "main"}}, upsert=True)
        claim = await db[SETTINGS].update_one({"key": "main", "weekly_last_week": {"$ne": week}}, {"$set": {"weekly_last_week": week}})
        if not claim.modified_count:
            return {"skipped": True, "reason": "already sent this week"}
    out = []
    for p in await weekly_preview(now, only_store):
        row = {k: p[k] for k in ("store", "head", "to", "mistakes", "month_fines")}
        to = to_override or p["to"]
        if not to:
            row["status"] = "skipped — the store head has no official e-mail"
        elif not p["mistakes"] and not s["weekly_send_when_zero"] and not to_override:
            row["status"] = "skipped — no mistakes"
        elif dry_run:
            row["status"] = "would send"
        else:
            r = await send_email([to], p["subject"], p["html"])
            row["status"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason')}"
        row["to"] = to
        out.append(row)
    if not dry_run:
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "week": week, "at": now.isoformat(), "by": requested_by or "scheduler", "rows": out})
    return {"week": week, "dry_run": dry_run, "sent": sum(1 for r in out if r["status"] in ("sent", "suppressed")), "rows": out}


class WeeklyIn(BaseModel):
    dry_run: bool = True
    store: Optional[str] = ""
    to_me: bool = False


@router.post("/weekly/run-now")
async def weekly_run_now(body: WeeklyIn, request: Request):
    """Preview (dry run) or send now. `to_me` sends every store's e-mail to the person pressing it instead of the store heads."""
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
    return await run_mistakes_weekly(force=True, dry_run=body.dry_run, requested_by=actor["employee_id"], only_store=body.store or "", to_override=me)


@router.get("/weekly/preview/{store}")
async def weekly_preview_html(store: str, request: Request):
    from fastapi.responses import HTMLResponse
    actor = await _actor(request)
    if not await can_edit(actor):
        raise HTTPException(status_code=403, detail="Only admins, HR and the COO can preview the Monday e-mail")
    rows = await weekly_preview(only_store=store)
    if not rows:
        raise HTTPException(status_code=404, detail="Unknown store")
    return HTMLResponse(rows[0]["html"])
