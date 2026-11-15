"""pt.523 — Monthly attendance sheet for salary: one row per employee, one cell per day of the month.
Each day is worked out automatically — machine / app punch → P, approved leave → AL / SL / UL / OL, holiday → H, duty-roster
or fixed weekly off (HO: the Weekly Off rule) → WO, otherwise a past day is A — and HR / Super Admin / 007 can change any day
(kept with who / when / why). HR locks the month when salary is done; only Super Admin / 007 unlock it. Payroll Processing reads
the same totals (paid days, absences, unpaid leave). Also feeds the BioTime day view ("who hasn't punched in")."""
import calendar
import io
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from database import db
from helpers.branch_scope import normalize_branch
from helpers.permissions import is_full_access, verify_permission
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api/attendance-sheet", tags=["Attendance sheet"])
EDITS, LOCKS, SETTINGS = "attendance_sheet_edits", "attendance_sheet_locks", "attendance_sheet_settings"
LATE_DEFAULTS = {"ho_start": "09:00", "store_start": "10:00", "dept_starts": {}, "employee_starts": {}, "monthly_allowance_min": 0,
                 "half_day_on": True, "half_day_every": 3}  # owner's rule: every 3rd counted late = half day
UAE = timezone(timedelta(hours=4))
CODES = {"P": "Present", "HD": "Half day", "A": "Absent", "WO": "Week off", "H": "Holiday", "AL": "Annual leave",
         "SL": "Sick leave", "UL": "Unpaid leave", "OL": "Other paid leave"}
PAID_FULL, UNPAID_FULL = {"P", "WO", "H", "AL", "SL", "OL"}, {"A", "UL"}
LEAVE_CODE = {"annual": "AL", "sick": "SL", "unpaid": "UL"}
DOW = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
COLORS = {"P": "DCFCE7", "HD": "FEF9C3", "A": "FEE2E2", "WO": "E0E7FF", "H": "F3E8FF", "AL": "CFFAFE", "SL": "FFEDD5", "UL": "FECACA", "OL": "E0F2FE"}


def _today() -> str:
    return datetime.now(UAE).date().isoformat()


def _hhmm(v) -> Optional[str]:
    if not v:
        return None
    if isinstance(v, str):
        try:
            v = datetime.strptime(v[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    if v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return v.astimezone(UAE).strftime("%H:%M")


def _month_days(month: str) -> List[str]:
    try:
        y, m = (int(x) for x in month.split("-"))
        n = calendar.monthrange(y, m)[1]
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="month must look like 2026-11")
    return [date(y, m, d).isoformat() for d in range(1, n + 1)]


def _expand(start: str, end: str, days: List[str]) -> List[str]:
    return [d for d in days if str(start)[:10] <= d <= str(end)[:10]]


async def _who(request: Request, action: str = "view") -> dict:
    """pt.526 — Permission Center 'Monthly Attendance Sheet' (default HR; Super Admin / 007 always): view · update (change days,
    late rules, no punch needed) · export · approve (lock the month). Only Super Admin / 007 unlock."""
    actor = current_actor(request) or {}
    eid, role = str(actor.get("employee_id") or ""), (actor.get("role") or "").strip().lower()
    if not eid or not await verify_permission(eid, "attendance_sheet", action):
        raise HTTPException(status_code=403, detail="Only HR, Super Admin and 007 (or people given 'Monthly Attendance Sheet' in the Permission Center) can do this")
    r = {a: await verify_permission(eid, "attendance_sheet", a) for a in ("update", "export", "approve")}
    return {**actor, "can_edit": r["update"], "can_export": r["export"], "can_lock": r["approve"], "can_unlock": is_full_access(eid, role)}


EMP_FIELDS = {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "biometric_id": 1, "date_of_joining": 1, "department": 1, "attendance_exempt": 1}


def _emp(u: dict) -> dict:
    return {"employee_id": u["employee_id"], "name": u.get("name") or "", "designation": u.get("designation") or "",
            "branch": normalize_branch(u.get("branch_id") or "") or "No branch",
            "punch_id": str(u.get("biometric_id") or "").strip() or None, "joined": str(u.get("date_of_joining") or "")[:10] or None,
            "department": str(u.get("department") or "").strip().upper(), "exempt": u.get("attendance_exempt") is True}


async def employees(branch: Optional[str] = None) -> List[dict]:
    out = []
    async for u in db.users.find({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}, "role": {"$ne": "superadmin"}}, EMP_FIELDS):
        e = _emp(u)
        if branch and branch != "ALL" and e["branch"] != normalize_branch(branch):
            continue
        out.append(e)
    out.sort(key=lambda x: (x["branch"], x["name"]))
    return out


async def late_settings() -> dict:
    s = await db[SETTINGS].find_one({"key": "late"}, {"_id": 0}) or {}
    return {**LATE_DEFAULTS, **{k: v for k, v in s.items() if k in LATE_DEFAULTS and v is not None}}


def _mins(hhmm: str) -> int:
    h, m = (int(x) for x in str(hhmm)[:5].split(":"))
    return h * 60 + m


def _start_for(emp: dict, roster_code: Optional[str], st: dict, shift_start: dict) -> str:
    """Expected start: the person's own time > their roster shift > their department's time > HO / store default."""
    return (st["employee_starts"].get(emp["employee_id"]) or (shift_start.get(roster_code) if roster_code else None)
            or st["dept_starts"].get(emp.get("department") or "") or (st["ho_start"] if emp["branch"] == "HO" else st["store_start"]))


async def codes_for(emps: List[dict], days: List[str]) -> Dict[str, Dict[str, dict]]:
    """{employee_id: {day: {c, a, n?, e?, i?, o?, h?, w?}}} — c = code shown, a = the automatic code.
    Worked out over whole Mon–Sun weeks so a store employee with no roster / fixed weekly off gets one assumed week off per week."""
    want = set(days)
    lo, hi = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    lo, hi = lo - timedelta(days=lo.weekday()), hi + timedelta(days=6 - hi.weekday())
    days = [(lo + timedelta(days=i)).isoformat() for i in range((hi - lo).days + 1)]
    eids, today = [e["employee_id"] for e in emps], _today()
    att: Dict[str, Dict[str, dict]] = {}
    async for a in db.attendance.find({"employee_id": {"$in": eids}, "date": {"$gte": days[0], "$lte": days[-1]}},
                                      {"_id": 0, "employee_id": 1, "date": 1, "check_in_time": 1, "check_out_time": 1, "working_hours": 1, "status": 1}):
        if a.get("check_in_time") or a.get("check_out_time") or a.get("status") == "present":
            att.setdefault(a["employee_id"], {})[a["date"]] = a
    leave: Dict[str, Dict[str, str]] = {}
    async for lr in db.leave_requests.find({"employee_id": {"$in": eids}, "status": "approved", "start_date": {"$lte": days[-1]}, "end_date": {"$gte": days[0]}},
                                           {"_id": 0, "employee_id": 1, "start_date": 1, "end_date": 1, "leave_type": 1}):
        for d in _expand(lr["start_date"], lr["end_date"], days):
            leave.setdefault(lr["employee_id"], {})[d] = LEAVE_CODE.get(str(lr.get("leave_type") or "").lower(), "OL")
    holidays = {h["date"]: h.get("name") or "Holiday" async for h in db.holidays.find({"date": {"$gte": days[0], "$lte": days[-1]}, "is_active": {"$ne": False}}, {"_id": 0, "date": 1, "name": 1})}
    roster: Dict[str, Dict[str, str]] = {}
    async for r in db.duty_rosters.find({"status": "published", "date_from": {"$lte": days[-1]}, "date_to": {"$gte": days[0]}}, {"_id": 0, "entries": 1, "published_at": 1}).sort("published_at", 1):
        for eid, row in (r.get("entries") or {}).items():
            for d, code in (row or {}).items():
                if days[0] <= d <= days[-1]:
                    roster.setdefault(eid, {})[d] = code
    fixed = {w["employee_id"]: w["dow"] async for w in db.duty_roster_weekly_off.find({"employee_id": {"$in": eids}, "dow": {"$ne": None}}, {"_id": 0, "employee_id": 1, "dow": 1})}
    ho_off = {(r.get("fixed_day") or "")[:3].lower() async for r in db.weekly_off_rules.find({"applies_to": "ho", "is_active": {"$ne": False}}, {"_id": 0, "fixed_day": 1}) if r.get("fixed_day")}
    edits: Dict[str, Dict[str, dict]] = {}
    async for e in db[EDITS].find({"employee_id": {"$in": eids}, "date": {"$gte": days[0], "$lte": days[-1]}}, {"_id": 0, "employee_id": 1, "date": 1, "code": 1, "note": 1, "by_name": 1, "at": 1}):
        edits.setdefault(e["employee_id"], {})[e["date"]] = e
    st = await late_settings()
    shift_start = {s["shift_id"]: (s.get("slots") or [{}])[0].get("start") async for s in db.shifts.find({}, {"_id": 0, "shift_id": 1, "slots": 1}) if (s.get("slots") or [{}])[0].get("start")}
    out: Dict[str, Dict[str, dict]] = {}
    for emp in emps:
        eid, row = emp["employee_id"], {}
        for d in days:
            dow = DOW[date.fromisoformat(d).weekday()]
            r = (roster.get(eid) or {}).get(d)
            off = r == "OFF" if r else (fixed.get(eid) == dow if emp["branch"] != "HO" else dow in ho_off)
            cell: dict = {}
            a = (att.get(eid) or {}).get(d)
            if emp.get("joined") and d < emp["joined"]:
                code = "-"
            elif a:
                code = "P"
                cell.update({k: v for k, v in (("i", _hhmm(a.get("check_in_time"))), ("o", _hhmm(a.get("check_out_time"))), ("h", a.get("working_hours"))) if v})
                why = "approved leave" if (leave.get(eid) or {}).get(d) else holidays.get(d) if d in holidays else "week off" if off else None
                if why:
                    cell["w"] = f"Worked on {why}"
                start = _start_for(emp, r, st, shift_start)
                if cell.get("i") and not emp.get("exempt") and not why and _mins(cell["i"]) > _mins(start):
                    cell.update({"l": _mins(cell["i"]) - _mins(start), "s": start})
            elif (leave.get(eid) or {}).get(d):
                code = leave[eid][d]
            elif d in holidays:
                code, cell["w"] = "H", holidays[d]
            elif off:
                code = "WO"
            elif emp.get("exempt") and d <= today:
                code, cell["w"] = "P", "No punch needed"
            elif d >= today:
                code = ""
            else:
                code = "A"
                if r == "LEAVE":
                    cell["w"] = "Roster says leave — no approved leave request"
            cell["a"] = code
            row[d] = cell
        if emp["branch"] != "HO" and not fixed.get(eid):  # retail: 1 day off a week — without a roster / fixed day, the first absence is that week's off
            for w in range(0, len(days), 7):
                week = days[w:w + 7]
                if any((roster.get(eid) or {}).get(d) for d in week) or any(row[d]["a"] == "WO" for d in week):
                    continue
                first = next((d for d in week if row[d]["a"] == "A"), None)
                if first:
                    row[first].update({"a": "WO", "w": "Assumed week off — no duty roster or fixed weekly off set"})
        used: Dict[str, int] = {}
        counted: Dict[str, int] = {}
        for d in days:  # monthly late allowance, then every Nth counted late → half day (when switched on)
            cell = row[d]
            if cell["a"] != "P" or not cell.get("l"):
                continue
            m = d[:7]
            used[m] = used.get(m, 0) + cell["l"]
            if used[m] > int(st["monthly_allowance_min"] or 0):
                cell["lc"] = 1
                counted[m] = counted.get(m, 0) + 1
                every = int(st["half_day_every"] or 0)
                if st["half_day_on"] and every and counted[m] % every == 0:
                    cell.update({"a": "HD", "w": f"Late no. {counted[m]} this month → half day"})
        for d in days:
            cell, ed = row[d], (edits.get(eid) or {}).get(d)
            if ed:
                cell.update({"c": ed["code"], "e": 1, "n": ed.get("note") or "", "by": ed.get("by_name") or ""})
            else:
                cell["c"] = cell["a"]
        out[eid] = {d: row[d] for d in days if d in want}
    return out


def totals(row: Dict[str, dict]) -> dict:
    t = {k: 0 for k in CODES}
    for cell in row.values():
        if cell["c"] in t:
            t[cell["c"]] += 1
    t["paid_days"] = sum(t[k] for k in PAID_FULL) + 0.5 * t["HD"]
    t["unpaid_days"] = sum(t[k] for k in UNPAID_FULL) + 0.5 * t["HD"]
    t["not_employed"] = sum(1 for cell in row.values() if cell["c"] == "-")  # before the joining date
    late = [cell for cell in row.values() if cell.get("l") and cell["c"] in ("P", "HD")]
    t["late_days"], t["late_min"], t["late_counted"] = len(late), sum(cell["l"] for cell in late), sum(1 for cell in late if cell.get("lc"))
    t["late_hd"] = sum(1 for cell in late if cell["a"] == "HD" and cell["c"] == "HD")  # half days made by the late rule (kept by HR)
    return t


async def month_totals(year: int, month: int) -> Dict[str, dict]:
    """Payroll: {employee_id: totals} for the month."""
    days = _month_days(f"{year}-{month:02d}")
    emps = await employees()
    grid = await codes_for(emps, days)
    return {e["employee_id"]: totals(grid[e["employee_id"]]) for e in emps}


async def _lock(month: str) -> dict:
    return await db[LOCKS].find_one({"month": month}, {"_id": 0}) or {"month": month, "locked": False}


async def build(month: str, branch: Optional[str] = None) -> dict:
    days = _month_days(month)
    every = await employees()
    emps = [e for e in every if not branch or branch == "ALL" or e["branch"] == normalize_branch(branch)]
    grid = await codes_for(emps, days) if emps else {}
    rows = []
    for e in emps:
        t = totals(grid[e["employee_id"]])
        rows.append({**e, "cells": grid[e["employee_id"]], "totals": t, "no_punch": not e["exempt"] and not (t["P"] or t["HD"]) and any(c["a"] == "A" for c in grid[e["employee_id"]].values())})
    return {"month": month, "days": days, "rows": rows, "codes": CODES, "lock": await _lock(month), "branches": sorted({e["branch"] for e in every}),
            "late_settings": await late_settings()}


@router.get("")
async def get_sheet(request: Request, month: str, branch: Optional[str] = None):
    who = await _who(request)
    return {**await build(month, branch), **{k: who[k] for k in ("can_edit", "can_export", "can_lock", "can_unlock")}}


@router.get("/me")
async def my_month(request: Request, month: str):
    """pt.526 — every employee's OWN month (app → Attendance → My Month): day codes, punch times, lates and the half-day rule."""
    eid = str((current_actor(request) or {}).get("employee_id") or "")
    u = await db.users.find_one({"employee_id": eid}, EMP_FIELDS) if eid else None
    if not u:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    days = _month_days(month)
    emp = _emp(u)
    row = (await codes_for([emp], days))[eid]
    st, t = await late_settings(), totals(row)
    every = int(st["half_day_every"] or 0) if st["half_day_on"] else 0
    out = [{"date": d, "dow": DOW[date.fromisoformat(d).weekday()], "code": c["c"], "label": CODES.get(c["c"], ""), "in": c.get("i"), "out": c.get("o"),
            "hours": c.get("h"), "late_min": c.get("l"), "late_counted": bool(c.get("lc")), "start": c.get("s"), "note": c.get("w"), "changed_by_hr": bool(c.get("e"))}
           for d, c in row.items()]
    return {"month": month, "employee_id": eid, "name": emp["name"], "branch": emp["branch"], "exempt": emp["exempt"], "days": out, "totals": t,
            "codes": CODES, "late_rule": {"every": every, "allowance_min": int(st["monthly_allowance_min"] or 0),
                                          "until_next_half_day": (every - t["late_counted"] % every) if every else None},
            "locked": bool((await _lock(month)).get("locked"))}


class CellIn(BaseModel):
    employee_id: str
    date: str
    code: str = ""   # "" → back to automatic
    note: str = ""


@router.put("/cell")
async def set_cell(body: CellIn, request: Request):
    who = await _who(request, "update")
    code = body.code.strip().upper()
    if code and code not in CODES:
        raise HTTPException(status_code=400, detail=f"Unknown code {code}")
    month = body.date[:7]
    days = _month_days(month)
    if body.date not in days:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")
    if (await _lock(month)).get("locked"):
        raise HTTPException(status_code=423, detail="This month is locked — Super Admin or 007 must unlock it first")
    emp = next((e for e in await employees() if e["employee_id"] == body.employee_id), None)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    now = datetime.now(timezone.utc).isoformat()
    by = {"employee_id": who.get("employee_id"), "name": who.get("name") or who.get("employee_id")}
    old = await db[EDITS].find_one({"employee_id": body.employee_id, "date": body.date}, {"_id": 0, "code": 1})
    hist = {"from": (old or {}).get("code"), "to": code or "auto", "note": body.note.strip()[:200], "by": by, "at": now}
    if code:
        await db[EDITS].update_one({"employee_id": body.employee_id, "date": body.date},
                                   {"$set": {"code": code, "note": body.note.strip()[:200], "by": by["employee_id"], "by_name": by["name"], "at": now},
                                    "$push": {"history": hist}}, upsert=True)
    else:
        await db[EDITS].delete_one({"employee_id": body.employee_id, "date": body.date})
        await db.attendance_sheet_edit_log.insert_one({"employee_id": body.employee_id, "date": body.date, **hist})
    grid = await codes_for([emp], days)
    return {"employee_id": body.employee_id, "date": body.date, "cell": grid[emp["employee_id"]][body.date], "totals": totals(grid[emp["employee_id"]])}


class LockIn(BaseModel):
    month: str
    locked: bool
    note: str = ""


@router.post("/lock")
async def lock_month(body: LockIn, request: Request):
    who = await _who(request, "approve")
    _month_days(body.month)
    if not body.locked and not who["can_unlock"]:
        raise HTTPException(status_code=403, detail="Only Super Admin or 007 can unlock a month")
    now = datetime.now(timezone.utc).isoformat()
    by = who.get("name") or who.get("employee_id")
    await db[LOCKS].update_one({"month": body.month}, {"$set": {"month": body.month, "locked": body.locked, "by": who.get("employee_id"), "by_name": by, "at": now},
                                                     "$push": {"history": {"locked": body.locked, "by": by, "at": now, "note": body.note.strip()[:200]}}}, upsert=True)
    return await _lock(body.month)


def _match(row: dict, q: str, code: str, day: str) -> bool:
    q = q.strip().lower()
    if q and not any(q in str(row.get(k) or "").lower() for k in ("employee_id", "name", "punch_id", "designation")):
        return False
    if code:
        cells = [row["cells"][day]] if day in row["cells"] else row["cells"].values()
        return any(c["c"] == code for c in cells)
    return True


@router.get("/export")
async def export_sheet(request: Request, month: str, branch: Optional[str] = None, q: str = "", code: str = "", day: str = ""):
    await _who(request, "export")
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    s = await build(month, branch)
    rows = [r for r in s["rows"] if _match(r, q, code.upper(), day)]
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    y, m = (int(x) for x in month.split("-"))
    ws.append([f"Attendance sheet · {calendar.month_name[m]} {y} · {branch or 'All branches'}" + (" · LOCKED" if s["lock"].get("locked") else "")])
    ws["A1"].font = Font(bold=True, size=13)
    tot_keys = list(CODES) + ["paid_days", "unpaid_days", "late_days", "late_min", "late_hd"]
    head = ["Emp ID", "Name", "Punch ID", "Branch", "Designation"] + [f"{int(d[8:])} {DOW[date.fromisoformat(d).weekday()][:2].title()}" for d in s["days"]] + \
           [k if k in CODES else {"paid_days": "Paid days", "unpaid_days": "Unpaid days", "late_days": "Late days", "late_min": "Late min", "late_hd": "Late half days"}[k] for k in tot_keys]
    ws.append(head)
    for c in ws[2]:
        c.font, c.alignment = Font(bold=True), Alignment(horizontal="center", wrap_text=True)
    for r in rows:
        ws.append([r["employee_id"], r["name"], r["punch_id"] or r["employee_id"], r["branch"], r["designation"]] + [r["cells"][d]["c"] for d in s["days"]] + [r["totals"][k] for k in tot_keys])
        for i, d in enumerate(s["days"]):
            cell = ws.cell(row=ws.max_row, column=6 + i)
            cell.alignment = Alignment(horizontal="center")
            if cell.value in COLORS:
                cell.fill = PatternFill("solid", fgColor=COLORS[cell.value])
    ws.freeze_panes = "F3"
    for i, w in enumerate([8, 28, 9, 13, 22], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for i in range(6, 6 + len(s["days"]) + len(tot_keys)):
        ws.column_dimensions[get_column_letter(i)].width = 5.5
    lg = wb.create_sheet("Legend")
    lg.append(["Code", "Meaning", "Counts as"])
    for k, v in CODES.items():
        lg.append([k, v, "paid" if k in PAID_FULL else "unpaid" if k in UNPAID_FULL else "half paid / half unpaid"])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = f"attendance-{month}-{(branch or 'all').replace(' ', '-').lower()}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{name}"'})


class LateIn(BaseModel):
    ho_start: str = "09:00"
    store_start: str = "10:00"
    dept_starts: Dict[str, str] = {}
    employee_starts: Dict[str, str] = {}
    monthly_allowance_min: int = 0
    half_day_on: bool = True
    half_day_every: int = 3


@router.get("/settings")
async def get_late_settings(request: Request):
    await _who(request)
    return await late_settings()


@router.put("/settings")
async def put_late_settings(body: LateIn, request: Request):
    """Start times for late check-ins (HO / stores / department / person), monthly late allowance and the 'every Nth late = half day' rule."""
    who = await _who(request, "update")
    def ok(t):
        try:
            return f"{_mins(t) // 60:02d}:{_mins(t) % 60:02d}" if 0 <= _mins(t) < 24 * 60 else None
        except (ValueError, TypeError):
            return None
    vals = {"ho_start": ok(body.ho_start), "store_start": ok(body.store_start)}
    if not all(vals.values()):
        raise HTTPException(status_code=400, detail="Start times must look like 09:00")
    dept = {str(k).strip().upper(): ok(v) for k, v in body.dept_starts.items() if str(k).strip()}
    emp = {str(k).strip(): ok(v) for k, v in body.employee_starts.items() if str(k).strip()}
    if not all(dept.values()) or not all(emp.values()):
        raise HTTPException(status_code=400, detail="Every start time must look like 09:00")
    if body.monthly_allowance_min < 0 or not 0 < body.half_day_every <= 31:
        raise HTTPException(status_code=400, detail="Allowance must be 0 or more and 'every N lates' between 1 and 31")
    doc = {**vals, "dept_starts": dept, "employee_starts": emp, "monthly_allowance_min": body.monthly_allowance_min,
           "half_day_on": body.half_day_on, "half_day_every": body.half_day_every,
           "updated_by": who.get("name") or who.get("employee_id"), "updated_at": datetime.now(timezone.utc).isoformat()}
    await db[SETTINGS].update_one({"key": "late"}, {"$set": doc}, upsert=True)
    return await late_settings()


class ExemptIn(BaseModel):
    employee_id: str
    exempt: bool


@router.put("/exempt")
async def set_exempt(body: ExemptIn, request: Request):
    """'No punch needed' (owners / partners): their working days count as present without a punch."""
    who = await _who(request, "update")
    r = await db.users.update_one({"employee_id": body.employee_id}, {"$set": {"attendance_exempt": body.exempt}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Employee not found")
    await db.audit_log.insert_one({"action": "attendance_exempt", "employee_id": body.employee_id, "value": body.exempt,
                                    "by": who.get("employee_id"), "at": datetime.now(timezone.utc).isoformat()})
    return {"employee_id": body.employee_id, "exempt": body.exempt}
