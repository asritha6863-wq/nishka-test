"""
BioTime 9.5 Integration Service
- Syncs attendance transactions from BioTime punching machines
- Terminal-to-branch mapping
- Mobile check-in toggle per employee
- Background sync every 10 minutes
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone, timedelta
from database import db
import httpx
import os
import asyncio
import logging

router = APIRouter(prefix="/api", tags=["BioTime"])
logger = logging.getLogger("routes.biotime_sync")

UAE_TZ = timezone(timedelta(hours=4))

BIOTIME_URL = os.environ.get("BIOTIME_URL", "")
BIOTIME_USERNAME = os.environ.get("BIOTIME_USERNAME", "")
BIOTIME_PASSWORD = os.environ.get("BIOTIME_PASSWORD", "")

# Default terminal-to-branch mapping
DEFAULT_TERMINAL_MAP = {
    "Abudhabi": "MUSAFFAH",
    "Abudhabi Hamdan": "HAMDAN",
    "Office": "HO",
    "HO": "HO",
    "KARAMA SHOP": "KARAMA",
    "BARSHA": "BARSHA",
}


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
    """Get terminal alias → branch name mapping from DB, falling back to defaults."""
    mappings = {}
    async for m in db.biotime_terminal_map.find({}, {"_id": 0}):
        mappings[m["terminal_alias"]] = m["branch_name"]
    if not mappings:
        return dict(DEFAULT_TERMINAL_MAP)
    return mappings


# ============ SYNC ENGINE ============

async def sync_biotime_transactions():
    """Main sync function - pulls new transactions and creates/updates attendance records."""
    if not BIOTIME_URL:
        logger.info("BioTime URL not configured, skipping sync")
        return {"status": "skipped", "reason": "no_config"}

    token = await get_biotime_token()
    if not token:
        logger.error("BioTime authentication failed")
        return {"status": "error", "reason": "auth_failed"}

    # Get last sync timestamp
    sync_state = await db.biotime_sync_state.find_one({"key": "last_sync"}, {"_id": 0})
    last_sync_id = (sync_state or {}).get("last_transaction_id", 0)

    now_uae = datetime.now(UAE_TZ)
    today_str = now_uae.strftime("%Y-%m-%d")

    # Fetch today's transactions (BioTime punch_time is in local UAE time)
    start_time = today_str + " 00:00:00"
    end_time = (now_uae + timedelta(days=1)).strftime("%Y-%m-%d") + " 00:00:00"

    terminal_map = await get_terminal_map()
    total_synced = 0
    total_skipped = 0
    page = 1

    while True:
        data = await fetch_biotime_transactions(token, start_time, end_time, page=page, page_size=200)
        if not data:
            break

        transactions = data.get("data", data.get("results", []))
        if not transactions:
            break

        for txn in transactions:
            txn_id = txn.get("id", 0)
            if txn_id <= last_sync_id:
                total_skipped += 1
                continue

            emp_code = str(txn.get("emp_code", "")).strip()
            if not emp_code:
                continue

            # Zero-pad to 3 digits to match Nishka One format (e.g., "18" -> "018")
            # But only if it's numeric and < 3 digits
            if emp_code.isdigit() and len(emp_code) < 3:
                emp_code_padded = emp_code.zfill(3)
            else:
                emp_code_padded = emp_code

            punch_time_str = txn.get("punch_time", "")
            punch_state = int(txn.get("punch_state", -1))  # 0=Check In, 1=Check Out
            terminal_alias = txn.get("terminal_alias", "")
            verify_type = txn.get("verify_type_display", "")

            # Parse punch time (BioTime stores in local UAE time)
            try:
                punch_dt = datetime.strptime(punch_time_str, "%Y-%m-%d %H:%M:%S")
                punch_dt = punch_dt.replace(tzinfo=UAE_TZ)
            except (ValueError, TypeError):
                continue

            punch_date = punch_dt.strftime("%Y-%m-%d")
            branch = terminal_map.get(terminal_alias, terminal_alias)

            # Check if employee exists in Nishka One
            user = await db.users.find_one(
                {"employee_id": {"$in": [emp_code, emp_code_padded]}},
                {"_id": 0, "employee_id": 1, "name": 1}
            )
            nishka_emp_id = user["employee_id"] if user else emp_code_padded

            # Find or create attendance record for this date
            existing = await db.attendance.find_one({
                "employee_id": nishka_emp_id,
                "date": punch_date,
            })

            if punch_state == 0:  # Check In
                if existing:
                    # Only update if no check-in yet or this is earlier
                    if not existing.get("check_in_time"):
                        await db.attendance.update_one(
                            {"_id": existing["_id"]},
                            {"$set": {
                                "check_in_time": punch_dt,
                                "location": branch,
                                "geo_branch": branch,
                                "geo_status": "biotime",
                                "source": "biotime",
                                "biotime_terminal": terminal_alias,
                                "biotime_verify": verify_type,
                                "status": "present",
                                "updated_at": now_uae,
                            }}
                        )
                        total_synced += 1
                    else:
                        total_skipped += 1
                else:
                    import uuid
                    att_id = f"ATT-{punch_date.replace('-','')}-{uuid.uuid4().hex[:6].upper()}"
                    await db.attendance.insert_one({
                        "attendance_id": att_id,
                        "employee_id": nishka_emp_id,
                        "date": punch_date,
                        "check_in_time": punch_dt,
                        "check_out_time": None,
                        "location": branch,
                        "status": "present",
                        "working_hours": None,
                        "geo_branch": branch,
                        "geo_status": "biotime",
                        "source": "biotime",
                        "biotime_terminal": terminal_alias,
                        "biotime_verify": verify_type,
                        "notes": None,
                        "face_match": None,
                        "auto_checked_out": False,
                        "created_at": now_uae,
                        "updated_at": now_uae,
                    })
                    total_synced += 1

            elif punch_state == 1:  # Check Out
                if existing and existing.get("check_in_time"):
                    ci_time = existing["check_in_time"]
                    if ci_time.tzinfo is None:
                        ci_time = ci_time.replace(tzinfo=timezone.utc)
                    hours = round((punch_dt - ci_time.astimezone(UAE_TZ)).total_seconds() / 3600, 2)
                    if hours < 0:
                        hours = 0

                    await db.attendance.update_one(
                        {"_id": existing["_id"]},
                        {"$set": {
                            "check_out_time": punch_dt,
                            "working_hours": hours,
                            "source": existing.get("source", "biotime"),
                            "biotime_checkout_terminal": terminal_alias,
                            "updated_at": now_uae,
                        }}
                    )
                    total_synced += 1
                elif existing:
                    total_skipped += 1
                else:
                    # Check-out without check-in - create record with just check-out
                    import uuid
                    att_id = f"ATT-{punch_date.replace('-','')}-{uuid.uuid4().hex[:6].upper()}"
                    await db.attendance.insert_one({
                        "attendance_id": att_id,
                        "employee_id": nishka_emp_id,
                        "date": punch_date,
                        "check_in_time": None,
                        "check_out_time": punch_dt,
                        "location": branch,
                        "status": "present",
                        "working_hours": None,
                        "geo_branch": branch,
                        "geo_status": "biotime",
                        "source": "biotime",
                        "biotime_terminal": terminal_alias,
                        "notes": "Check-out without check-in (BioTime)",
                        "auto_checked_out": False,
                        "created_at": now_uae,
                        "updated_at": now_uae,
                    })
                    total_synced += 1

            # Track highest transaction ID
            if txn_id > last_sync_id:
                last_sync_id = txn_id

        # Check for next page
        next_url = data.get("next")
        if not next_url:
            break
        page += 1

    # Save sync state
    await db.biotime_sync_state.update_one(
        {"key": "last_sync"},
        {"$set": {
            "key": "last_sync",
            "last_transaction_id": last_sync_id,
            "last_sync_time": now_uae.isoformat(),
            "records_synced": total_synced,
            "records_skipped": total_skipped,
        }},
        upsert=True,
    )

    logger.info(f"BioTime sync complete: {total_synced} synced, {total_skipped} skipped")
    return {
        "status": "success",
        "synced": total_synced,
        "skipped": total_skipped,
        "last_transaction_id": last_sync_id,
    }


# ============ BACKGROUND SYNC TASK ============

async def biotime_sync_loop():
    """Background loop that syncs every 10 minutes."""
    logger.info("BioTime Sync: Background loop started (every 10 minutes)")
    while True:
        try:
            result = await sync_biotime_transactions()
            logger.info(f"BioTime Sync: {result}")
        except Exception as e:
            logger.error(f"BioTime Sync error: {e}")
        await asyncio.sleep(600)  # 10 minutes


# ============ API ENDPOINTS ============

@router.get("/biotime/status")
async def biotime_status():
    """Get BioTime integration status and last sync info."""
    sync_state = await db.biotime_sync_state.find_one({"key": "last_sync"}, {"_id": 0})
    terminal_map = await get_terminal_map()

    # Count today's BioTime records
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    biotime_count = await db.attendance.count_documents({
        "date": today,
        "source": "biotime",
    })

    # Count mobile check-in enabled employees (pt.432 — effective: all staff minus blocked, or the per-person flag)
    from routes.mobile_punch import get_settings as _mp_settings
    if (await _mp_settings()).get("all_staff"):
        mobile_enabled = await db.users.count_documents({"is_active": {"$ne": False}, "mobile_checkin_blocked": {"$ne": True}})
    else:
        mobile_enabled = await db.users.count_documents({"allow_mobile_checkin": True})

    return {
        "configured": bool(BIOTIME_URL),
        "biotime_url": BIOTIME_URL if BIOTIME_URL else None,
        "last_sync": sync_state,
        "terminal_mapping": terminal_map,
        "today_biotime_records": biotime_count,
        "mobile_checkin_enabled_employees": mobile_enabled,
    }


@router.post("/biotime/sync-now")
async def trigger_sync():
    """Manually trigger BioTime sync."""
    result = await sync_biotime_transactions()
    return result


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
    token = await get_biotime_token()
    if not token:
        raise HTTPException(status_code=500, detail="Could not authenticate with BioTime")

    now_uae = datetime.now(UAE_TZ)
    start = now_uae.strftime("%Y-%m-%d") + " 00:00:00"
    end = (now_uae + timedelta(days=1)).strftime("%Y-%m-%d") + " 00:00:00"

    data = await fetch_biotime_transactions(token, start, end, page_size=500)
    if not data:
        raise HTTPException(status_code=500, detail="Failed to fetch transactions")

    terminal_map = await get_terminal_map()
    transactions = data.get("data", data.get("results", []))
    result = []
    for txn in transactions:
        emp_code = str(txn.get("emp_code", ""))
        result.append({
            "emp_code": emp_code,
            "name": txn.get("first_name", ""),
            "punch_time": txn.get("punch_time", ""),
            "punch_state": "Check In" if txn.get("punch_state") == 0 else "Check Out",
            "terminal": txn.get("terminal_alias", ""),
            "branch": terminal_map.get(txn.get("terminal_alias", ""), txn.get("terminal_alias", "")),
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


@router.get("/biotime/sync-history")
async def get_sync_history():
    """Get BioTime attendance records synced today."""
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    records = []
    async for rec in db.attendance.find(
        {"date": today, "source": "biotime"},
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
            "branch": rec.get("geo_branch"),
            "terminal": rec.get("biotime_terminal"),
            "hours": rec.get("working_hours"),
            "source": rec.get("source", "unknown"),
        })
    return {"count": len(records), "records": records}
