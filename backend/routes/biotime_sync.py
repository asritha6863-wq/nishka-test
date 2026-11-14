"""
BioTime 9.5 Integration Service
- Syncs attendance transactions from BioTime punching machines
- Terminal-to-branch mapping
- Mobile check-in toggle per employee
- Background sync every hour (pt.523)
"""
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone, timedelta
from database import db
import httpx
import asyncio
import logging

router = APIRouter(prefix="/api", tags=["BioTime"])
logger = logging.getLogger("routes.biotime_sync")

UAE_TZ = timezone(timedelta(hours=4))

from routes.biotime_attendance import _cfg, missing_cfg, not_set_msg

BIOTIME_URL, BIOTIME_USERNAME, BIOTIME_PASSWORD = _cfg()


def _need_cfg() -> None:
    if missing_cfg():
        raise HTTPException(status_code=400, detail=not_set_msg())



# ============ PYDANTIC MODELS ============

class TerminalMappingInput(BaseModel):
    terminal_alias: str
    branch_name: str

class MobileCheckinToggle(BaseModel):
    employee_id: str
    allow_mobile: bool

class BulkMobileToggle(BaseModel):
    employee_ids: List[str]
    allow_mobile: bool


# ============ BIOTIME API CLIENT ============

async def get_biotime_token():
    """Authenticate with BioTime and get JWT token."""
    if not BIOTIME_URL or not BIOTIME_USERNAME:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{BIOTIME_URL}/jwt-api-token-auth/",
                json={"username": BIOTIME_USERNAME, "password": BIOTIME_PASSWORD},
            )
            if resp.status_code == 200:
                return resp.json().get("token")
    except Exception as e:
        logger.error(f"BioTime auth failed: {e}")
    return None


async def fetch_biotime_transactions(token: str, start_time: str, end_time: str, page: int = 1, page_size: int = 100):
    """Fetch attendance transactions from BioTime."""
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{BIOTIME_URL}/iclock/api/transactions/",
                params={
                    "start_time": start_time,
                    "end_time": end_time,
                    "page": page,
                    "page_size": page_size,
                },
                headers={"Authorization": f"JWT {token}"},
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as e:
        logger.error(f"BioTime fetch transactions failed: {e}")
    return None


async def fetch_biotime_employees(token: str, page: int = 1, page_size: int = 200):
    """Fetch employee list from BioTime."""
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{BIOTIME_URL}/personnel/api/employees/",
                params={"page": page, "page_size": page_size},
                headers={"Authorization": f"JWT {token}"},
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as e:
        logger.error(f"BioTime fetch employees failed: {e}")
    return None


# ============ TERMINAL MAPPING ============

async def get_terminal_map():
    """Terminal alias → store: the built-in list (every machine on the account) with the portal's edits on top."""
    from routes.biotime_attendance import terminal_map
    return await terminal_map()


# ============ SYNC ENGINE ============

async def sync_biotime_transactions(from_day: Optional[str] = None):
    """pt.503 — machine punches → attendance (earliest in / latest out of machine + app); see routes/biotime_attendance.py."""
    from routes.biotime_attendance import sync
    return await sync(from_day)


# ============ BACKGROUND SYNC TASK ============

async def biotime_sync_loop():
    """Background loop that syncs every hour (pt.523 — was 10 minutes)."""
    logger.info("BioTime Sync: Background loop started (every hour)")
    from routes.biotime_attendance import ensure_indexes
    await ensure_indexes()
    while True:
        try:
            result = await sync_biotime_transactions()
            logger.info(f"BioTime Sync: {result}")
        except Exception as e:
            logger.error(f"BioTime Sync error: {e}")
        await asyncio.sleep(3600)  # 1 hour


# ============ API ENDPOINTS ============

@router.get("/biotime/status")
async def biotime_status():
    """Get BioTime integration status and last sync info."""
    sync_state = await db.biotime_sync_state.find_one({"key": "last_sync"}, {"_id": 0})
    last_attempt = await db.biotime_sync_state.find_one({"key": "last_attempt"}, {"_id": 0})
    terminal_map = await get_terminal_map()

    # Count today's BioTime records
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    biotime_count = await db.attendance.count_documents({"date": today, "machine_punches.0": {"$exists": True}})

    # Count mobile check-in enabled employees (pt.432 — effective: all staff minus blocked, or the per-person flag)
    from routes.mobile_punch import get_settings as _mp_settings
    if (await _mp_settings()).get("all_staff"):
        mobile_enabled = await db.users.count_documents({"is_active": {"$ne": False}, "mobile_checkin_blocked": {"$ne": True}})
    else:
        mobile_enabled = await db.users.count_documents({"allow_mobile_checkin": True})

    return {
        "configured": not missing_cfg(),
        "missing_settings": missing_cfg(),
        "not_configured_reason": not_set_msg() if missing_cfg() else None,
        "biotime_url": BIOTIME_URL if BIOTIME_URL else None,
        "last_sync": sync_state,
        "last_attempt": last_attempt,  # pt.503 — every run (this server or production) with its error, if any
        "waiting_numbers": await db.biotime_punches.distinct("emp_code", {"employee_id": None}),
        "terminal_mapping": terminal_map,
        "today_biotime_records": biotime_count,
        "mobile_checkin_enabled_employees": mobile_enabled,
    }


@router.post("/biotime/sync-now")
async def trigger_sync(from_date: Optional[str] = None):
    """Manually trigger BioTime sync. pt.503 — from_date=YYYY-MM-DD re-reads older days (max 62 days back)."""
    _need_cfg()
    if from_date:
        try:
            d = datetime.strptime(from_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="from_date must be YYYY-MM-DD")
        if (datetime.now(UAE_TZ).date() - d).days > 62:
            raise HTTPException(status_code=400, detail="from_date can be at most 62 days back")
    return await sync_biotime_transactions(from_date)


async def _require_hr(request: Request) -> str:
    from helpers.session_auth import actor_id
    from routes.mobile_punch import can_edit
    me = actor_id(request)
    if not me or not await can_edit(me):
        raise HTTPException(status_code=403, detail="Only HR / admins can change Punch IDs")
    return me


class PunchIdLinks(BaseModel):
    links: List[dict]


@router.post("/biotime/punch-ids")
async def biotime_set_punch_ids(body: PunchIdLinks, request: Request):
    """pt.504 — HR links machine numbers to people: [{employee_id, punch_id}] ('' clears). Past punches move at once."""
    from routes.biotime_attendance import set_punch_ids
    if not body.links or len(body.links) > 500:
        raise HTTPException(status_code=400, detail="Send 1–500 links")
    return await set_punch_ids(body.links, by=await _require_hr(request))


async def _sheet(file: UploadFile):
    from routes.biotime_attendance import read_sheet
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 5 MB)")
    try:
        return read_sheet(content, file.filename or "")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Could not read the sheet: {e}"[:200])


@router.post("/biotime/punch-ids/preview")
async def biotime_punch_ids_preview(request: Request, file: UploadFile = File(...), employee_col: Optional[int] = Form(None), punch_col: Optional[int] = Form(None)):
    """pt.504 — HRMS Excel/CSV (employee ID + punch ID columns) → what would be linked. Nothing is saved."""
    from routes.biotime_attendance import guess_columns, sheet_links
    await _require_hr(request)
    header, rows = await _sheet(file)
    ge, gp = guess_columns(header)
    ec, pc = (employee_col if employee_col is not None else ge), (punch_col if punch_col is not None else gp)
    links = await sheet_links(header, rows, ec, pc) if ec is not None and pc is not None and ec != pc else []
    return {"columns": header, "employee_col": ec, "punch_col": pc, "rows": len(rows), "links": links,
            "ok": sum(x["status"] == "ok" for x in links), "unknown_employee": sum(x["status"] == "unknown_employee" for x in links)}


@router.post("/biotime/punch-ids/import")
async def biotime_punch_ids_import(request: Request, file: UploadFile = File(...), employee_col: int = Form(...), punch_col: int = Form(...)):
    from routes.biotime_attendance import sheet_links, set_punch_ids
    me = await _require_hr(request)
    header, rows = await _sheet(file)
    if employee_col == punch_col or max(employee_col, punch_col) >= len(header):
        raise HTTPException(status_code=400, detail="Pick two different columns")
    links = [x for x in await sheet_links(header, rows, employee_col, punch_col) if x["status"] == "ok"]
    if not links:
        raise HTTPException(status_code=400, detail="No rows with a known employee ID and a punch ID")
    res = await set_punch_ids(links, by=me)
    return {**res, "imported": len(links)}


@router.get("/biotime/staff-check")
async def biotime_staff_check(request: Request):
    """pt.503 — machine staff numbers vs Nishka One: name looks different / number not in Nishka One."""
    from routes.biotime_attendance import staff_check
    await _require_hr(request)
    _need_cfg()
    try:
        return await staff_check()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"BioTime did not answer: {e}"[:200])


@router.get("/biotime/terminal-mapping")
async def get_terminal_mapping():
    """Get terminal alias to branch name mapping."""
    mapping = await get_terminal_map()
    return {"mapping": mapping}


@router.post("/biotime/terminal-mapping")
async def save_terminal_mapping(item: TerminalMappingInput):
    """Save or update a terminal-to-branch mapping."""
    await db.biotime_terminal_map.update_one(
        {"terminal_alias": item.terminal_alias},
        {"$set": {
            "terminal_alias": item.terminal_alias,
            "branch_name": item.branch_name.upper(),
            "updated_at": datetime.now(UAE_TZ),
        }},
        upsert=True,
    )
    return {"message": f"Mapped '{item.terminal_alias}' -> '{item.branch_name.upper()}'"}


@router.delete("/biotime/terminal-mapping/{alias}")
async def delete_terminal_mapping(alias: str):
    """Delete a terminal mapping."""
    await db.biotime_terminal_map.delete_one({"terminal_alias": alias})
    return {"message": f"Deleted mapping for '{alias}'"}


@router.get("/biotime/today-transactions")
async def get_today_transactions():
    """Fetch today's live transactions from BioTime (not from DB, directly from BioTime API)."""
    _need_cfg()
    token = await get_biotime_token()
    if not token:
        raise HTTPException(status_code=500, detail="Could not authenticate with BioTime")

    now_uae = datetime.now(UAE_TZ)
    start = now_uae.strftime("%Y-%m-%d") + " 00:00:00"
    end = (now_uae + timedelta(days=1)).strftime("%Y-%m-%d") + " 00:00:00"

    data = await fetch_biotime_transactions(token, start, end, page_size=500)
    if not data:
        raise HTTPException(status_code=500, detail="Failed to fetch transactions")

    from routes.biotime_attendance import branch_for
    terminal_map = await get_terminal_map()
    transactions = data.get("data", data.get("results", []))
    result = []
    for txn in transactions:
        emp_code = str(txn.get("emp_code", ""))
        result.append({
            "emp_code": emp_code,
            "name": txn.get("first_name", ""),
            "punch_time": txn.get("punch_time", ""),
            "punch_state": "Check Out" if str(txn.get("punch_state")).strip() == "1" else "Check In",
            "terminal": txn.get("terminal_alias", ""),
            "branch": branch_for(txn.get("terminal_alias", ""), terminal_map),
            "verify_type": txn.get("verify_type_display", ""),
        })

    return {
        "count": data.get("count", len(result)),
        "transactions": result,
    }


@router.get("/biotime/employees")
async def get_biotime_employees():
    """Fetch employee list from BioTime to verify mapping."""
    token = await get_biotime_token()
    if not token:
        raise HTTPException(status_code=500, detail="Could not authenticate with BioTime")

    all_employees = []
    page = 1
    while True:
        data = await fetch_biotime_employees(token, page=page, page_size=200)
        if not data:
            break
        employees = data.get("data", data.get("results", []))
        if not employees:
            break
        for emp in employees:
            all_employees.append({
                "emp_code": str(emp.get("emp_code", "")),
                "name": f"{emp.get('first_name', '')} {emp.get('last_name', '') or ''}".strip(),
                "hire_date": emp.get("hire_date"),
                "has_fingerprint": emp.get("fingerprint", "-") != "-",
                "has_face": emp.get("face", "-") != "-",
            })
        if not data.get("next"):
            break
        page += 1

    return {"count": len(all_employees), "employees": all_employees}


# ============ MOBILE CHECK-IN TOGGLE ============

@router.post("/biotime/mobile-checkin-toggle")
async def toggle_mobile_checkin(item: MobileCheckinToggle):
    """Enable or disable mobile check-in for an employee. pt.432 — while "all staff" is on, OFF = per-person block."""
    from routes.mobile_punch import get_settings as _mp_settings
    all_staff = (await _mp_settings()).get("all_staff")
    upd = {"mobile_checkin_blocked": not item.allow_mobile} if all_staff else {"allow_mobile_checkin": item.allow_mobile}
    result = await db.users.update_one(
        {"employee_id": item.employee_id},
        {"$set": upd},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Employee not found")
    return {
        "message": f"Mobile check-in {'enabled' if item.allow_mobile else 'disabled'} for {item.employee_id}",
        "employee_id": item.employee_id,
        "allow_mobile": item.allow_mobile,
    }


@router.post("/biotime/mobile-checkin-bulk")
async def bulk_toggle_mobile_checkin(item: BulkMobileToggle):
    """Enable or disable mobile check-in for multiple employees."""
    from routes.mobile_punch import get_settings as _mp_settings
    all_staff = (await _mp_settings()).get("all_staff")
    upd = {"mobile_checkin_blocked": not item.allow_mobile} if all_staff else {"allow_mobile_checkin": item.allow_mobile}
    result = await db.users.update_many(
        {"employee_id": {"$in": item.employee_ids}},
        {"$set": upd},
    )
    return {
        "message": f"Mobile check-in {'enabled' if item.allow_mobile else 'disabled'} for {result.modified_count} employees",
        "modified_count": result.modified_count,
    }


@router.get("/biotime/mobile-checkin-list")
async def get_mobile_checkin_list():
    """Get all employees with their (effective) mobile check-in status."""
    from routes.mobile_punch import get_settings as _mp_settings, may_punch, punch_places
    from routes.branches import get_branches
    from helpers.branch_scope import normalize_branch
    s = await _mp_settings()
    employees = []
    async for user in db.users.find(
        {"is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch": 1, "branch_id": 1, "assigned_branches": 1, "allow_mobile_checkin": 1, "mobile_checkin_blocked": 1, "is_active": 1, "punch_stores": 1}
    ).sort("employee_id", 1):
        ok, _ = await may_punch(user, s)
        employees.append({
            "employee_id": user.get("employee_id"),
            "name": user.get("name", ""),
            "role": user.get("role", ""),
            "branch": user.get("branch") or user.get("branch_id") or "",
            "allow_mobile": ok,
            "blocked": bool(user.get("mobile_checkin_blocked")),
            "punch_places": punch_places(user), "punch_stores": user.get("punch_stores") or [],  # pt.502
        })
    stores = sorted({normalize_branch(b.get("name")) for b in await get_branches() if b.get("name")} | {"HO"})
    return {"employees": employees, "all_staff": bool(s.get("all_staff")), "stores": stores}


@router.get("/biotime/day")
async def biotime_day(request: Request, date: Optional[str] = None):
    """pt.523 — one day's punches (machine + app) with name and Punch ID, plus who was expected but has no punch."""
    from routes.attendance_sheet import codes_for, employees
    from helpers.branch_scope import normalize_branch
    await _require_hr(request)
    day = date or datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")
    emps = await employees()
    by_id = {e["employee_id"]: e for e in emps}

    def t(v):
        if not v:
            return None
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return v.astimezone(UAE_TZ).strftime("%I:%M %p")
    records = []
    async for rec in db.attendance.find({"date": day, "$or": [{"check_in_time": {"$ne": None}}, {"check_out_time": {"$ne": None}}]},
                                        {"_id": 0, "employee_id": 1, "check_in_time": 1, "check_out_time": 1, "working_hours": 1, "machine_punches": 1,
                                         "machine_branch": 1, "geo_branch": 1, "biotime_terminal": 1, "source": 1}).sort("check_in_time", 1):
        e = by_id.get(rec["employee_id"])
        if not e:
            u = await db.users.find_one({"employee_id": rec["employee_id"]}, {"_id": 0, "name": 1, "is_test_account": 1, "biometric_id": 1, "branch_id": 1})
            if not u or u.get("is_test_account"):
                continue
            e = {"name": u.get("name"), "punch_id": u.get("biometric_id"), "branch": normalize_branch(u.get("branch_id") or "")}
        uae_in, uae_out = [(v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v).astimezone(UAE_TZ) if v else None for v in (rec.get("check_in_time"), rec.get("check_out_time"))]
        records.append({"employee_id": rec["employee_id"], "name": e.get("name") or "", "punch_id": e.get("punch_id"), "home_branch": e.get("branch"),
                        "check_in": t(rec.get("check_in_time")), "check_out": t(rec.get("check_out_time")),
                        "in_sort": uae_in.strftime("%Y%m%d%H%M%S") if uae_in else "",
                        "out_sort": uae_out.strftime("%Y%m%d%H%M%S") if uae_out else "",
                        "branch": rec.get("machine_branch") or rec.get("geo_branch"), "terminal": rec.get("biotime_terminal"),
                        "punches": " · ".join(f"{p['at']} {p['state']}" for p in rec.get("machine_punches") or []),
                        "hours": rec.get("working_hours"), "source": rec.get("source") or "unknown"})
    grid = await codes_for(emps, [day]) if emps else {}
    future = day > datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    not_punched, away = [], {}
    for e in emps:
        c = grid[e["employee_id"]][day]["c"]
        if c in ("A", "") and not future:
            not_punched.append({"employee_id": e["employee_id"], "name": e["name"], "punch_id": e["punch_id"], "branch": e["branch"], "designation": e["designation"]})
        elif c not in ("P", "HD", "A", "", "-"):
            away[c] = away.get(c, 0) + 1
    return {"date": day, "count": len(records), "records": records, "not_punched": not_punched, "away": away,
            "branches": sorted({e["branch"] for e in emps})}


@router.get("/biotime/sync-history")
async def get_sync_history():
    """Get BioTime attendance records synced today."""
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    records = []
    async for rec in db.attendance.find(
        {"date": today, "machine_punches.0": {"$exists": True}},
        {"_id": 0}
    ).sort("check_in_time", 1):
        ci = rec.get("check_in_time")
        co = rec.get("check_out_time")
        if ci and ci.tzinfo is None:
            ci = ci.replace(tzinfo=timezone.utc).astimezone(UAE_TZ)
        if co and co.tzinfo is None:
            co = co.replace(tzinfo=timezone.utc).astimezone(UAE_TZ)
        records.append({
            "employee_id": rec.get("employee_id"),
            "date": rec.get("date"),
            "check_in": ci.strftime("%I:%M %p") if ci else None,
            "check_out": co.strftime("%I:%M %p") if co else None,
            "branch": rec.get("machine_branch") or rec.get("geo_branch"),
            "terminal": rec.get("biotime_terminal"),
            "punches": " · ".join(f"{p['at']} {p['state']}" for p in rec.get("machine_punches") or []),
            "hours": rec.get("working_hours"),
            "source": rec.get("source", "unknown"),
        })
    return {"count": len(records), "records": records}
