"""pt.505 — Today's Attendance board: every person's punch-in / punch-out (machine or app, which store), hours worked,
lateness against the published duty roster, not-in-yet / absent / leave / weekly off, any past day + Excel.
Owner, HR and Bushra (165) see every store; store managers / directors see only their own stores."""
import io
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from database import db
from helpers.branch_scope import normalize_branch
from helpers.permissions import can_download, download_modules
from routes.duty_roster import role_of, _shifts, _shift_start, _code_label, _weekly_offs, _leave_days, OFF, LEAVE, DOW, _TEST_SCOPE
from routes.mobile_punch import can_edit, GEO_LABEL

router = APIRouter(prefix="/api/attendance/board", tags=["Attendance board"])
UAE = timezone(timedelta(hours=4))
VIEW_ALL_IDS = {"165"}  # Bushra (Chairman Secretary) — owner's request
MANAGER_ROLES = ("manager", "store_manager")
NO_STORE = "NO STORE"
STATUS_LABEL = {
    "not_in": "Not punched in yet", "late": "Late", "no_punch_in": "No punch-in", "absent": "Absent", "on_time": "On time",
    "present": "Punched in", "worked_on_off": "Worked on weekly off", "not_due": "Shift not started", "on_leave": "On leave",
    "weekly_off": "Weekly off", "holiday": "Public holiday",
}
ORDER = list(STATUS_LABEL)
IN_STATUSES = ("late", "on_time", "present", "worked_on_off")


async def board_scope(eid: str) -> dict:
    r = await role_of(eid)
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "role": 1}) or {}
    all_ = r["view_all"] or eid in VIEW_ALL_IDS or await can_edit(eid)
    stores = set(r["maker_stores"]) | set(r["approver_stores"])
    if (u.get("role") or "").lower() in MANAGER_ROLES and r["branch"] and r["branch"] != "HO":
        stores.add(r["branch"])
    return {"all": all_, "stores": sorted(stores), "allowed": all_ or bool(stores)}


def _uae(t) -> Optional[datetime]:
    if not t:
        return None
    if isinstance(t, str):
        try:
            t = datetime.fromisoformat(t.replace("Z", "+00:00"))
        except ValueError:
            return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(UAE)


def _hm(t: Optional[datetime]) -> Optional[str]:
    return t.strftime("%H:%M") if t else None


def _dur(hours: Optional[float]) -> Optional[str]:
    if hours is None:
        return None
    m = int(round(hours * 60))
    return f"{m // 60}h {m % 60:02d}m"


def _source(att: dict, which: str) -> Optional[str]:
    t = _uae(att.get(f"check_{which}_time"))
    if not t:
        return None
    m = _uae(att.get(f"machine_{which}"))
    if m and abs((m - t).total_seconds()) < 2:
        return "machine"
    if att.get("source") == "biotime" and not att.get(f"app_{which}"):
        return "machine"
    return "app"


def _place(att: dict, which: str, src: Optional[str]) -> Optional[str]:
    if src == "machine":
        state = "in" if which == "in" else "out"
        hits = [p for p in (att.get("machine_punches") or []) if p.get("state") == state]
        p = (hits[0] if which == "in" else hits[-1]) if hits else {}
        return p.get("branch") or att.get("machine_branch") or att.get("location")
    if src == "app":
        return att.get("geo_branch") or att.get("location")
    return None


def _day(date: Optional[str]) -> str:
    today = datetime.now(UAE).date()
    if not date:
        return today.isoformat()
    try:
        d = datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(400, "Date must be YYYY-MM-DD")
    if d > today:
        raise HTTPException(400, "Pick today or an earlier day")
    return d.isoformat()


async def _people(sc: dict) -> List[dict]:
    q: dict = {"is_active": {"$ne": False}, "status": {"$ne": "inactive"}, "employee_id": {"$ne": "superadmin"}}
    if not _TEST_SCOPE.get():
        q["is_test_account"] = {"$ne": True}
    out = []
    async for u in db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1}):
        b = normalize_branch(u.get("branch_id") or "")
        b = NO_STORE if b in ("", "NONE") else b
        if sc["all"] or b in sc["stores"]:
            out.append({**u, "branch": b})
    return out


async def _duty_codes(day: str) -> Dict[str, str]:
    codes: Dict[str, str] = {}
    async for r in db.duty_rosters.find({"status": "published", "date_from": {"$lte": day}, "date_to": {"$gte": day}}, {"_id": 0, "entries": 1}):
        for eid, row in (r.get("entries") or {}).items():
            if (row or {}).get(day):
                codes[eid] = row[day]
    return codes


async def _ho_off_day() -> Optional[str]:
    r = await db.weekly_off_rules.find_one({"applies_to": "ho", "is_active": {"$ne": False}, "fixed_day": {"$nin": [None, ""]}}, {"_id": 0, "fixed_day": 1})
    return (r or {}).get("fixed_day", "")[:3].lower() or None


def _row(p: dict, att: Optional[dict], code: Optional[str], shifts: dict, wo_dow: Optional[str], leave: bool, holiday: Optional[str], day: str, now: datetime) -> dict:
    att = att or {}
    rejected = att.get("status") == "punch_rejected"
    ci = None if rejected else _uae(att.get("check_in_time"))
    co = None if rejected else _uae(att.get("check_out_time"))
    in_src, out_src = (None, None) if rejected else (_source(att, "in"), _source(att, "out"))
    hours = att.get("working_hours") if ci and co else None
    if ci and co and hours is None:
        hours = round((co - ci).total_seconds() / 3600, 2)
    still_in = bool(ci and not co and day == now.date().isoformat())
    so_far = round((now - ci).total_seconds() / 3600, 2) if still_in else None
    start = _shift_start(code, shifts) if code and code not in (OFF, LEAVE) else None
    geo = att.get("geo_status")
    row = {"employee_id": p["employee_id"], "name": p.get("name") or p["employee_id"], "designation": p.get("designation") or "", "branch": p["branch"],
           "duty_code": code, "duty": _code_label(code, shifts) if code else None, "shift_start": start,
           "check_in": _hm(ci), "in_source": in_src, "in_place": _place(att, "in", in_src),
           "check_out": _hm(co), "out_source": out_src, "out_place": _place(att, "out", out_src),
           "hours": hours, "hours_text": _dur(hours), "still_in": still_in, "hours_so_far": so_far, "hours_so_far_text": _dur(so_far),
           "geo_flag": GEO_LABEL.get(geo, geo) if in_src == "app" and geo and geo != "within_range" else None,
           "note": "App punch rejected by the manager" if rejected else (att.get("notes") or None), "late_min": 0}
    is_off = code == OFF or (not code and wo_dow and DOW[datetime.strptime(day, "%Y-%m-%d").weekday()] == wo_dow)
    if leave or code == LEAVE or att.get("status") == "on_leave":
        st = "on_leave"
    elif is_off:
        st = "worked_on_off" if ci else "weekly_off"
    elif holiday and not ci and not co:
        st, row["note"] = "holiday", holiday
    elif ci:
        st = "present"
        if start:
            late = int((ci - datetime.combine(ci.date(), datetime.strptime(start, "%H:%M").time(), UAE)).total_seconds() // 60)
            st, row["late_min"] = ("late", late) if late > 0 else ("on_time", 0)
    elif co:
        st = "no_punch_in"
    else:
        sched = datetime.combine(datetime.strptime(day, "%Y-%m-%d").date(), datetime.strptime(start, "%H:%M").time(), UAE) if start else None
        if day < now.date().isoformat():
            st = "absent"
        elif sched and now < sched:
            st = "not_due"
        else:
            st = "not_in"
            if sched:
                row["late_min"] = int((now - sched).total_seconds() // 60)
    row["status"], row["status_label"] = st, STATUS_LABEL[st]
    return row


async def build_board(eid: str, date: Optional[str], branch: Optional[str]) -> dict:
    sc = await board_scope(eid)
    if not sc["allowed"]:
        raise HTTPException(403, "Only the owner, HR and store managers can see staff attendance")
    b = normalize_branch(branch or "")
    if b and not sc["all"] and b not in sc["stores"]:
        raise HTTPException(403, "Not your store")
    day, now = _day(date), datetime.now(UAE)
    people = await _people(sc)
    branches = sorted({p["branch"] for p in people}, key=lambda x: (x != "HO", x == NO_STORE, x))
    people = [p for p in people if not b or p["branch"] == b]
    ids = [p["employee_id"] for p in people]
    atts = {a["employee_id"]: a async for a in db.attendance.find({"date": day, "employee_id": {"$in": ids}}, {"_id": 0, "selfie_image": 0, "selfie_thumb": 0, "face_descriptor": 0})}
    codes = await _duty_codes(day)
    shifts = {s["shift_id"]: s for s in await _shifts()}
    wo = await _weekly_offs(ids)
    leave = await _leave_days(ids, [day])
    ho_off = await _ho_off_day()
    hol = (await db.holidays.find_one({"date": day, "is_active": {"$ne": False}}, {"_id": 0, "name": 1}) or {}).get("name")

    def _wo(p):
        return (wo.get(p["employee_id"]) or {}).get("dow") or (ho_off if p["branch"] == "HO" else None)
    rows = [_row(p, atts.get(p["employee_id"]), codes.get(p["employee_id"]), shifts, _wo(p), p["employee_id"] in leave, hol, day, now) for p in people]
    rows.sort(key=lambda x: (x["branch"] != "HO", x["branch"] == NO_STORE, x["branch"], ORDER.index(x["status"]), -x["late_min"], x["name"]))
    stores: Dict[str, dict] = {}
    for x in rows:
        s = stores.setdefault(x["branch"], {"branch": x["branch"], "total": 0, "in": 0, "rostered": False, **{k: 0 for k in ORDER}})
        s["total"] += 1
        s[x["status"]] += 1
        s["in"] += x["status"] in IN_STATUSES
        s["rostered"] = s["rostered"] or bool(x["duty_code"])
    summary = {k: sum(1 for x in rows if x["status"] == k) for k in ORDER}
    summary.update(total=len(rows), **{"in": sum(1 for x in rows if x["status"] in IN_STATUSES)},
                   still_in=sum(1 for x in rows if x["still_in"]), checked_out=sum(1 for x in rows if x["check_out"]),
                   machine=sum(1 for x in rows if x["in_source"] == "machine"), app=sum(1 for x in rows if x["in_source"] == "app"))
    sync = await db.biotime_sync_state.find_one({"key": "last_attempt"}, {"_id": 0, "at": 1, "status": 1}) or {}
    sync_at = _uae(sync.get("at"))
    return {"date": day, "is_today": day == now.date().isoformat(), "as_of": now.strftime("%H:%M"), "view_all": sc["all"], "holiday": hol,
            "branch": b or None, "branches": branches,
            "summary": summary, "stores": list(stores.values()), "rows": rows, "status_labels": STATUS_LABEL,
            "machine_sync": {"at": sync_at.strftime("%d/%m %H:%M") if sync_at else None, "status": sync.get("status")}}


@router.get("/access")
async def board_access(employee_id: str = Query(...)):
    sc = await board_scope(employee_id)
    return {"allowed": sc["allowed"], "all": sc["all"], "stores": sc["stores"]}


async def can_excel(eid: str) -> bool:
    """pt.616 — the Excel button: roles that keep downloads, or the personal switch in the Permission Center."""
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1, "department": 1, "download_access": 1}) or {}
    return can_download(u) or "attendance_board" in download_modules(u)


@router.get("")
async def board(employee_id: str = Query(...), date: Optional[str] = None, branch: Optional[str] = None):
    d = await build_board(employee_id, date, branch)
    return {**d, "excel": await can_excel(employee_id)}


@router.get("/export")
async def board_export(employee_id: str = Query(...), date: Optional[str] = None, branch: Optional[str] = None, status: Optional[str] = None):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    d = await build_board(employee_id, date, branch)
    want = {x.strip() for x in (status or "").split(",") if x.strip()}
    rows = [x for x in d["rows"] if not want or x["status"] in want]
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    nice = datetime.strptime(d["date"], "%Y-%m-%d").strftime("%a %d/%m/%Y")
    ws.append([f"Nishka Jewellery — Staff attendance — {nice}" + (f" — {d['branch']}" if d["branch"] else " — all stores")])
    s = d["summary"]
    ws.append([f"{s['in']} punched in · {s['late']} late · {s['not_in'] + s['absent']} not in · {s['on_leave']} on leave · {s['weekly_off']} weekly off · as of {d['as_of']} UAE"])
    ws.append([])
    header = ["Store", "Employee ID", "Name", "Designation", "Duty", "Shift start", "Punch in", "In from", "In at", "Punch out", "Out from", "Out at", "Hours worked", "Late (min)", "Status", "Note"]
    ws.append(header)
    ws["A1"].font = Font(bold=True, size=13)
    for c in ws[4]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1E293B")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    fills = {"late": "FEF3C7", "not_in": "FEE2E2", "absent": "FEE2E2", "no_punch_in": "FFEDD5", "on_leave": "E0F2FE", "weekly_off": "F1F5F9", "worked_on_off": "EDE9FE"}
    src = {"machine": "Punch machine", "app": "App"}
    for x in rows:
        hours = x["hours_text"] or (f"{x['hours_so_far_text']} so far" if x["still_in"] else "")
        ws.append([x["branch"], x["employee_id"], x["name"], x["designation"], x["duty"] or "", x["shift_start"] or "", x["check_in"] or "", src.get(x["in_source"], ""), x["in_place"] or "",
                   x["check_out"] or "", src.get(x["out_source"], ""), x["out_place"] or "", hours, x["late_min"] or "", x["status_label"], " · ".join(filter(None, [x["geo_flag"], x["note"]]))])
        if x["status"] in fills:
            ws.cell(row=ws.max_row, column=15).fill = PatternFill("solid", fgColor=fills[x["status"]])
    for i, w in enumerate([14, 11, 32, 28, 26, 10, 9, 14, 14, 9, 14, 14, 14, 10, 22, 36]):
        ws.column_dimensions[chr(ord("A") + i)].width = w
    ws.freeze_panes = "D5"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"Staff-Attendance-{d['date']}" + (f"-{d['branch'].replace(' ', '')}" if d["branch"] else "")
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{fname}.xlsx"'})
