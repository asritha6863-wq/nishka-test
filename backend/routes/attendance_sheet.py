"""pt.523 — Monthly attendance sheet for salary: one row per employee, one cell per day of the month.
Each day is worked out automatically — machine / app punch → P, approved leave → AL / SL / UL / OL, holiday → H, duty-roster
or fixed weekly off (HO: the Weekly Off rule) → WO, otherwise a past day is A — and HR / Super Admin / 007 can change any day
(kept with who / when / why). HR locks the month when salary is done; only Super Admin / 007 unlock it. Payroll Processing reads
the same totals (paid days, absences, unpaid leave). Also feeds the BioTime day view ("who hasn't punched in")."""
import calendar
import io
import re
import uuid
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
# pt.527 — owner's rules: late minutes add up per pay period; 30 min tolerance, then ½ day cut and another ½ day for every further 30 min
# (the old 'every 3rd late = ½ day' is kept, switched off; HR can add more rules). WhatsApp warning after 15 min.
# Pay period = 26th of last month → 25th (cut-off); 26th → month end is paid as present and checked next month
# (pt.543: only approved unpaid leave on those days is cut next month — absences there are not).
LATE_RULE_DEFAULTS = [
    {"id": "tolerance30", "name": "30 min tolerance", "kind": "minutes", "on": True, "tolerance_min": 30, "step_min": 30, "halves": 1},
    {"id": "every3", "name": "Every 3rd late = ½ day", "kind": "count", "on": False, "every": 3, "grace_min": 0, "halves": 1},
]
LATE_DEFAULTS = {"ho_start": "09:00", "store_start": "10:00", "dept_starts": {}, "employee_starts": {}, "late_rules": LATE_RULE_DEFAULTS,
                 "warn_on": True, "warn_at_min": 15, "cut_notice_on": True, "cutoff_day": 25, "cutoff_start": "2026-11-01",
                 "messages_live": False, "messages_live_by": None, "messages_live_at": None}  # staff WhatsApp starts once HR has checked the sheet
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


def _next_month(y: int, m: int) -> tuple:
    return (y + 1, 1) if m == 12 else (y, m + 1)


def _prev_month(y: int, m: int) -> tuple:
    return (y - 1, 12) if m == 1 else (y, m - 1)


def period_key(d: str, cut: int) -> str:
    """Pay month a day's lates / absences belong to: after the cut-off day → next month's salary."""
    if cut and int(d[8:]) > cut:
        return "%d-%02d" % _next_month(int(d[:4]), int(d[5:7]))
    return d[:7]


def pay_period(year: int, month: int, st: dict, carry_all: bool = False) -> dict:
    """This month's salary: carried = last month after the cut-off (absences cut now) · head = 1st → cut-off · tail = after the
    cut-off, paid as present (checked in next month's salary). Days before 'cutoff_start' are never carried (go-live)."""
    days = _month_days(f"{year}-{month:02d}")
    cut = int(st.get("cutoff_day") or 0)
    if not cut or cut >= len(days):
        return {"carried": [], "head": days, "tail": []}
    py, pm = _prev_month(year, month)
    start = "" if carry_all else str(st.get("cutoff_start") or "")
    carried = [d for d in _month_days(f"{py}-{pm:02d}") if int(d[8:]) > cut and d >= start]
    return {"carried": carried, "head": days[:cut], "tail": days[cut:]}


def halves(n: int) -> str:
    """2 → '1 day', 3 → '1½ days', 1 → '½ day'."""
    whole, half = divmod(int(n), 2)
    if not whole:
        return "½ day"
    return f"{whole}{'½' if half else ''} day{'s' if whole > 1 or half else ''}"


def active_rules(st: dict) -> List[dict]:
    return [r for r in st.get("late_rules") or [] if r.get("on")]


def rule_text(r: dict) -> str:
    cut = "1 day" if int(r.get("halves") or 1) == 2 else "½ day"
    if r.get("kind") == "count":
        grace = f" (lates of {r['grace_min']} min or less don't count)" if r.get("grace_min") else ""
        return f"every {r.get('every')} lates in a pay period = {cut} cut{grace}"
    return f"{r.get('tolerance_min')} min late allowed per pay period, then {cut} cut and another {cut} for every further {r.get('step_min')} min"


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


def _start_for(emp: dict, roster_code: Optional[str], st: dict, shift_start: dict, check_in: str = "") -> str:
    """Expected start: the person's own time > their roster shift > their department's time > HO start; store staff with no roster
    get the Shift Master start closest to their punch (13:59 → 14:00 afternoon shift, 10:55 → 10:00), else the store default."""
    own = (st["employee_starts"].get(emp["employee_id"]) or (shift_start.get(roster_code) if roster_code else None)
           or st["dept_starts"].get(emp.get("department") or ""))
    if own:
        return own
    if emp["branch"] == "HO":
        return st["ho_start"]
    starts = sorted(set(shift_start.values()))
    if check_in and starts:
        return min(starts, key=lambda x: (abs(_mins(check_in) - _mins(x)), _mins(x)))
    return st["store_start"]


async def codes_for(emps: List[dict], days: List[str]) -> Dict[str, Dict[str, dict]]:
    """{employee_id: {day: {c, a, n?, e?, i?, o?, h?, w?}}} — c = code shown, a = the automatic code.
    Worked out over whole Mon–Sun weeks so a store employee with no roster / fixed weekly off gets one assumed week off per week."""
    want = set(days)
    st = await late_settings()
    cut = int(st.get("cutoff_day") or 0)
    lo, hi = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
    y, m = (int(x) for x in period_key(days[0], cut).split("-"))
    pp = pay_period(y, m, st, carry_all=True)
    lo = min(lo, date.fromisoformat((pp["carried"] or pp["head"])[0]))  # lates add up from the start of the pay period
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
    shift_start = {s["shift_id"]: (s.get("slots") or [{}])[0].get("start") async for s in db.shifts.find({}, {"_id": 0, "shift_id": 1, "slots": 1}) if (s.get("slots") or [{}])[0].get("start")}
    rules, start = active_rules(st), str(st.get("cutoff_start") or "")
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
                start = _start_for(emp, r, st, shift_start, cell.get("i") or "")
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
        for d in days:
            cell, ed = row[d], (edits.get(eid) or {}).get(d)
            if ed:
                cell.update({"c": ed["code"], "e": 1, "n": ed.get("note") or "", "by": ed.get("by_name") or ""})
            else:
                cell["c"] = cell["a"]
        _late_cuts(row, days, rules, cut, start)
        out[eid] = {d: row[d] for d in days if d in want}
    return out


def _late_cuts(row: Dict[str, dict], days: List[str], rules: List[dict], cut: int, start: str) -> None:
    """pt.527 — every active late rule over the pay period: 'minutes' = late minutes add up, past the tolerance ½ day (or 1 day) and the same
    again for every further step; 'count' = every Nth late (above the grace minutes) cuts. Days before go-live stay in their calendar month."""
    used: Dict[str, int] = {}
    seen: Dict[tuple, int] = {}
    cuts: Dict[tuple, int] = {}
    for d in days:
        cell = row[d]
        if cell["c"] != "P" or not cell.get("l"):
            continue
        p = period_key(d, cut) if d >= start else d[:7]
        used[p] = used.get(p, 0) + cell["l"]
        cell["u"] = used[p]
        got, why = {}, []
        for r in rules:
            k, h = (r["id"], p), int(r.get("halves") or 1)
            if r.get("kind") == "count":
                if cell["l"] <= int(r.get("grace_min") or 0):
                    continue
                seen[k] = seen.get(k, 0) + 1
                cell["lc"] = 1
                if int(r.get("every") or 0) and seen[k] % int(r["every"]) == 0:
                    got[r["id"]], cuts[k] = h, cuts.get(k, 0) + h
                    why.append(f"Late no. {seen[k]} this pay period ({r.get('name')}) → {halves(cuts[k])} cut")
                continue
            tol, step = int(r.get("tolerance_min") or 0), int(r.get("step_min") or 0)
            if used[p] <= tol:
                continue
            cell["lc"] = 1
            n = (-(-(used[p] - tol) // step) if step else 1) * h
            if n > cuts.get(k, 0):
                got[r["id"]], cuts[k] = n - cuts.get(k, 0), n
                why.append(f"Late {used[p]} min this pay period (allowed {tol} min) → {halves(n)} cut")
        if got:
            cell.update({"cut": sum(got.values()), "rc": got, "w": " · ".join(why)})


def totals(row: Dict[str, dict]) -> dict:
    t = {k: 0 for k in CODES}
    for cell in row.values():
        if cell["c"] in t:
            t[cell["c"]] += 1
    late = [cell for cell in row.values() if cell.get("l") and cell["c"] == "P"]
    t["late_days"], t["late_min"], t["late_counted"] = len(late), sum(cell["l"] for cell in late), sum(1 for cell in late if cell.get("lc"))
    t["late_hd"] = sum(cell.get("cut", 0) for cell in late)  # pt.527 — half days cut by the late rules
    by: Dict[str, int] = {}
    for cell in late:
        for rid, n in (cell.get("rc") or {}).items():
            by[rid] = by.get(rid, 0) + n
    t["late_by_rule"] = by
    t["paid_days"] = sum(t[k] for k in PAID_FULL) + 0.5 * t["HD"] - 0.5 * t["late_hd"]
    t["unpaid_days"] = sum(t[k] for k in UNPAID_FULL) + 0.5 * t["HD"] + 0.5 * t["late_hd"]
    t["not_employed"] = sum(1 for cell in row.values() if cell["c"] == "-")  # before the joining date
    return t


async def month_totals(year: int, month: int) -> Dict[str, dict]:
    """Payroll: {employee_id: totals} for this month's pay period (cut-off rule) — see pay_period()."""
    st = await late_settings()
    pp = pay_period(year, month, st)
    window = pp["carried"] + pp["head"]
    emps = await employees()
    grid = await codes_for(emps, window) if emps and window else {}
    out = {}
    for e in emps:
        row = grid.get(e["employee_id"], {})
        t = totals(row)
        t["not_employed"] = sum(1 for d in pp["head"] if row[d]["c"] == "-") + sum(1 for d in pp["tail"] if e.get("joined") and d < e["joined"])
        t["assumed_present"] = sum(1 for d in pp["tail"] if not (e.get("joined") and d < e["joined"]))
        t["P"] += t["assumed_present"]
        t["paid_days"] += t["assumed_present"]
        carried = totals({d: row[d] for d in pp["carried"]})
        # pt.543 — owner: from the 26th → month end only APPROVED unpaid leave is cut (in this salary); absences / half days there aren't
        excused = carried["A"] + 0.5 * carried["HD"]
        t["unpaid_days"] -= excused
        t["paid_days"] += excused
        t["carried_unpaid"] = carried["UL"]
        t["carried_excused"] = excused
        t["window"] = {"from": window[0] if window else None, "to": window[-1] if window else None,
                       "carried_from": pp["carried"][0] if pp["carried"] else None, "assumed_from": pp["tail"][0] if pp["tail"] else None}
        out[e["employee_id"]] = t
    return out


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
    st = await late_settings()
    pp = pay_period(int(month[:4]), int(month[5:7]), st)
    window = [d for d in pp["carried"] + pp["head"] if d <= _today()]
    grid = await codes_for([emp], sorted(set(days) | set(window)))
    row, prow = {d: grid[eid][d] for d in days}, {d: grid[eid][d] for d in window}
    t, pt = totals(row), totals(prow)
    rules = rule_status(st, pt, prow)
    first = next((r for r in rules if r["kind"] == "minutes"), {})
    out = [{"date": d, "dow": DOW[date.fromisoformat(d).weekday()], "code": c["c"], "label": CODES.get(c["c"], ""), "in": c.get("i"), "out": c.get("o"),
            "hours": c.get("h"), "late_min": c.get("l"), "late_counted": bool(c.get("lc")), "late_cut": c.get("cut", 0), "start": c.get("s"),
            "note": c.get("w"), "changed_by_hr": bool(c.get("e"))}
           for d, c in row.items()]
    return {"month": month, "employee_id": eid, "name": emp["name"], "branch": emp["branch"], "exempt": emp["exempt"], "days": out, "totals": t,
            "codes": CODES, "late_rule": {"tolerance_min": first.get("tolerance_min"), "step_min": first.get("step_min"), "warn_at_min": int(st.get("warn_at_min") or 0),
                                          "period_from": (pp["carried"] or pp["head"])[0], "period_to": pp["head"][-1], "used_min": pt["late_min"],
                                          "late_days": pt["late_days"], "half_days_cut": pt["late_hd"], "minutes_to_next_cut": first.get("to_next_min"), "rules": rules},
            "locked": bool((await _lock(month)).get("locked"))}


def rule_status(st: dict, pt: dict, prow: Dict[str, dict]) -> List[dict]:
    """Each active late rule for one person this pay period: what it says, how much it has cut, how far to the next cut."""
    out = []
    for r in active_rules(st):
        h, n = int(r.get("halves") or 1), pt["late_by_rule"].get(r["id"], 0)
        row = {"id": r["id"], "name": r.get("name"), "kind": r.get("kind"), "text": rule_text(r), "half_days_cut": n}
        if r.get("kind") == "count":
            every = int(r.get("every") or 0)
            counted = sum(1 for c in prow.values() if c["c"] == "P" and (c.get("l") or 0) > int(r.get("grace_min") or 0))
            row.update({"every": every, "counted": counted, "to_next_lates": (every - counted % every) if every else None})
        else:
            tol, step = int(r.get("tolerance_min") or 0), int(r.get("step_min") or 0)
            nxt = tol + step * (n // h) if step or not n else None
            row.update({"tolerance_min": tol, "step_min": step, "to_next_min": (nxt - pt["late_min"] + 1) if nxt is not None else None})
        out.append(row)
    return out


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


class LateRuleIn(BaseModel):
    id: str = ""
    name: str
    kind: str = "minutes"   # minutes · count
    on: bool = True
    tolerance_min: int = 30
    step_min: int = 30
    every: int = 3
    grace_min: int = 0
    halves: int = 1         # 1 = ½ day · 2 = 1 day per cut


class LateIn(BaseModel):
    ho_start: str = "09:00"
    store_start: str = "10:00"
    dept_starts: Dict[str, str] = {}
    employee_starts: Dict[str, str] = {}
    late_rules: List[LateRuleIn] = []
    warn_on: bool = True
    warn_at_min: int = 15
    cut_notice_on: bool = True
    cutoff_day: int = 25
    cutoff_start: str = "2026-11-01"


@router.get("/settings")
async def get_late_settings(request: Request):
    await _who(request)
    return await late_settings()


@router.put("/settings")
async def put_late_settings(body: LateIn, request: Request):
    """Start times for late check-ins (HO / stores / department / person), late tolerance / ½-day steps / WhatsApp warning and the salary cut-off day."""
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
    if body.warn_at_min < 0 or not 0 <= body.cutoff_day <= 28:
        raise HTTPException(status_code=400, detail="The warning must be 0 or more minutes and the cut-off day 0–28 (0 = whole calendar month)")
    rules = _clean_rules(body.late_rules)
    try:
        date.fromisoformat(body.cutoff_start)
    except ValueError:
        raise HTTPException(status_code=400, detail="'Carry absences from' must be a date like 2026-11-01")
    doc = {**vals, "dept_starts": dept, "employee_starts": emp, "late_rules": rules, "warn_on": body.warn_on, "warn_at_min": body.warn_at_min,
           "cut_notice_on": body.cut_notice_on, "cutoff_day": body.cutoff_day, "cutoff_start": body.cutoff_start,
           "updated_by": who.get("name") or who.get("employee_id"), "updated_at": datetime.now(timezone.utc).isoformat()}
    await db[SETTINGS].update_one({"key": "late"}, {"$set": doc}, upsert=True)
    return await late_settings()


def _clean_rules(items: List[LateRuleIn]) -> List[dict]:
    if len(items) > 10:
        raise HTTPException(status_code=400, detail="Keep 10 late rules or fewer")
    out, ids = [], set()
    for r in items:
        name, kind = r.name.strip(), r.kind.strip().lower()
        if not 2 <= len(name) <= 40 or kind not in ("minutes", "count") or r.halves not in (1, 2):
            raise HTTPException(status_code=400, detail="Every late rule needs a name (2–40 letters), a type and a cut of ½ day or 1 day")
        if kind == "minutes" and not (0 <= r.tolerance_min <= 600 and 1 <= r.step_min <= 600):
            raise HTTPException(status_code=400, detail=f"'{name}': allowed minutes 0–600 and 'every further' 1–600 minutes")
        if kind == "count" and not (1 <= r.every <= 31 and 0 <= r.grace_min <= 120):
            raise HTTPException(status_code=400, detail=f"'{name}': 'every N lates' 1–31 and ignore-under 0–120 minutes")
        rid = re.sub(r"[^a-z0-9]", "", r.id.lower())[:24] or f"r{uuid.uuid4().hex[:6]}"
        while rid in ids:
            rid = f"r{uuid.uuid4().hex[:6]}"
        ids.add(rid)
        base = {"id": rid, "name": name, "kind": kind, "on": r.on, "halves": r.halves}
        out.append({**base, **({"tolerance_min": r.tolerance_min, "step_min": r.step_min} if kind == "minutes" else {"every": r.every, "grace_min": r.grace_min})})
    return out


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
