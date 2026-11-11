"""pt.503 — BioTime 9.5 punches → Nishka One attendance (and so the duty-roster attendance match).

Every punch is kept in `biotime_punches` (one row per BioTime transaction id). A person's day is then rebuilt from all
their machine punches merged with the app punch: the EARLIEST punch-in and the LATEST punch-out of either count (owner's
rule). A check-out before 05:00 belongs to the previous day's shift. Machine numbers are trusted as Nishka One employee
IDs ("36" → "036"); punches of a number not in Nishka One wait in `biotime_punches` and are applied once HR adds the person.
"""
import asyncio
import logging
import os
import re
import socket
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Set, Tuple

import httpx
from pymongo.errors import BulkWriteError

from database import db

logger = logging.getLogger("routes.biotime_attendance")
UAE = timezone(timedelta(hours=4))
PUNCHES = "biotime_punches"
NIGHT_CUTOFF_HOUR = 5
LOOKBACK_DAYS = 2
_lock = asyncio.Lock()

DEFAULT_TERMINAL_MAP = {
    "Abudhabi": "MUSAFFAH", "Abudhabi Hamdan": "HAMDAN", "Office": "HO", "HO": "HO", "KARAMA NEW OFFICE": "HO",
    "KARAMA SHOP": "KARAMA", "Barsha": "BARSHA", "Sharjah safari": "SAFARI MALL", "GRAND MALL-AL QUOZ": "AL QUOZ",
}


def _cfg() -> Tuple[str, str, str]:
    return (os.environ.get("BIOTIME_URL") or "").rstrip("/"), os.environ.get("BIOTIME_USERNAME") or "", os.environ.get("BIOTIME_PASSWORD") or ""


def employee_id_for(code) -> str:
    code = str(code or "").strip()
    return code.zfill(3) if code.isdigit() and len(code) < 3 else code


def work_day(local: datetime, state: int) -> str:
    if state == 1 and local.hour < NIGHT_CUTOFF_HOUR:
        return (local - timedelta(days=1)).date().isoformat()
    return local.date().isoformat()


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


async def terminal_map() -> Dict[str, str]:
    m = dict(DEFAULT_TERMINAL_MAP)
    async for x in db.biotime_terminal_map.find({}, {"_id": 0}):
        m[x["terminal_alias"]] = x["branch_name"]
    return m


def branch_for(alias: str, tmap: Dict[str, str]) -> str:
    low = {k.strip().lower(): v for k, v in tmap.items()}
    return low.get((alias or "").strip().lower()) or (alias or "").strip().upper()


async def _token(client: httpx.AsyncClient) -> str:
    url, user, pw = _cfg()
    r = await client.post(f"{url}/jwt-api-token-auth/", json={"username": user, "password": pw})
    if r.status_code != 200 or not (r.json() or {}).get("token"):
        raise RuntimeError(f"BioTime sign-in refused (HTTP {r.status_code})")
    return r.json()["token"]


async def _pages(client: httpx.AsyncClient, token: str, path: str, params: dict) -> List[dict]:
    url, rows, page = _cfg()[0], [], 1
    while page <= 200:
        r = await client.get(f"{url}{path}", params={**params, "page": page, "page_size": 200}, headers={"Authorization": f"JWT {token}"})
        if r.status_code != 200:
            raise RuntimeError(f"BioTime {path} answered HTTP {r.status_code}")
        d = r.json() or {}
        rows += d.get("data") or d.get("results") or []
        if not d.get("next"):
            return rows
        page += 1
    return rows


async def fetch_transactions(from_day: str, to_day: str) -> List[dict]:
    async with httpx.AsyncClient(timeout=45) as client:
        token = await _token(client)
        return await _pages(client, token, "/iclock/api/transactions/", {"start_time": f"{from_day} 00:00:00", "end_time": f"{to_day} 00:00:00"})


async def fetch_employees() -> List[dict]:
    async with httpx.AsyncClient(timeout=45) as client:
        token = await _token(client)
        return await _pages(client, token, "/personnel/api/employees/", {})


async def store_punches(txns: List[dict], tmap: Dict[str, str]) -> Tuple[Set[Tuple[str, str]], int]:
    """Save new machine punches; → (the (employee_id, work_day) pairs that changed, how many punches were new)."""
    ids = [t.get("id") for t in txns if t.get("id") is not None]
    have = set(await db[PUNCHES].distinct("txn_id", {"txn_id": {"$in": ids}})) if ids else set()
    known = set(await db.users.distinct("employee_id", {"employee_id": {"$in": list({employee_id_for(t.get("emp_code")) for t in txns})}}))
    new, touched = [], set()
    for t in txns:
        if t.get("id") in have or t.get("id") is None:
            continue
        try:
            local = datetime.strptime(str(t.get("punch_time")), "%Y-%m-%d %H:%M:%S").replace(tzinfo=UAE)
            state = int(str(t.get("punch_state", "0")).strip() or 0)
        except (TypeError, ValueError):
            continue
        eid = employee_id_for(t.get("emp_code"))
        if not eid:
            continue
        day = work_day(local, state)
        new.append({"txn_id": t["id"], "emp_code": str(t.get("emp_code")).strip(), "employee_id": eid, "bt_name": " ".join(x for x in (t.get("first_name"), t.get("last_name")) if x),
                    "punch_at": local.astimezone(timezone.utc), "local": local.strftime("%Y-%m-%d %H:%M"), "work_day": day, "state": 1 if state == 1 else 0,
                    "terminal": t.get("terminal_alias") or "", "branch": branch_for(t.get("terminal_alias"), tmap), "verify": t.get("verify_type_display") or "",
                    "matched": eid in known, "applied": False, "stored_at": datetime.now(timezone.utc)})
        touched.add((eid, day))
    if new:
        try:
            await db[PUNCHES].insert_many(new, ordered=False)
        except BulkWriteError:  # another server stored some of them a moment ago
            pass
    return touched, len(new)


def machine_times(punches: List[dict]) -> Tuple[Optional[datetime], Optional[datetime]]:
    """Earliest punch-in and latest punch-out on the machine (a check-out with no punch-in still counts as the out)."""
    ins = [_utc(p["punch_at"]) for p in punches if p["state"] == 0]
    first_in = min(ins) if ins else None
    outs = [_utc(p["punch_at"]) for p in punches if p["state"] == 1 and (first_in is None or _utc(p["punch_at"]) > first_in)]
    return first_in, (max(outs) if outs else None)


def merge_day(att: Optional[dict], m_in: Optional[datetime], m_out: Optional[datetime]) -> dict:
    """Earliest in / latest out of machine + app. The app's own times are remembered (app_in / app_out) so a later app punch
    or a re-sync never loses them; whatever we wrote last is merged_in / merged_out."""
    att = att or {}
    first = "merged_in" not in att
    ci, co = _utc(att.get("check_in_time")), _utc(att.get("check_out_time"))
    app_in = ci if (first or ci != _utc(att.get("merged_in"))) else _utc(att.get("app_in"))
    app_out = co if (first or co != _utc(att.get("merged_out"))) else _utc(att.get("app_out"))
    if att.get("source") == "biotime" and first:  # a pre-pt.503 machine row — nothing from the app on it
        app_in = app_out = None
    ins = [x for x in (app_in, m_in) if x]
    new_in = min(ins) if ins else None
    outs = [x for x in (app_out, m_out) if x and (new_in is None or x > new_in)]
    new_out = max(outs) if outs else None
    hours = round((new_out - new_in).total_seconds() / 3600, 2) if new_in and new_out else None
    return {"check_in_time": new_in, "check_out_time": new_out, "working_hours": hours, "app_in": app_in, "app_out": app_out,
            "merged_in": new_in, "merged_out": new_out, "machine_in": m_in, "machine_out": m_out}


async def apply_day(eid: str, day: str, create: bool = True) -> Optional[str]:
    r = await _apply_day(eid, day, create)
    if r:
        await db[PUNCHES].update_many({"employee_id": eid, "work_day": day}, {"$set": {"applied": True}})
    return r


async def _apply_day(eid: str, day: str, create: bool = True) -> Optional[str]:
    punches = await db[PUNCHES].find({"employee_id": eid, "work_day": day}, {"_id": 0}).sort("punch_at", 1).to_list(200)
    if not punches or not await db.users.find_one({"employee_id": eid}, {"_id": 1}):
        return None
    m_in, m_out = machine_times(punches)
    branch = next((p["branch"] for p in punches if p["state"] == 0), punches[0]["branch"])
    log = [{"at": p["local"][11:], "state": "in" if p["state"] == 0 else "out", "terminal": p["terminal"], "branch": p["branch"], "verify": p["verify"]} for p in punches]
    att = await db.attendance.find_one({"employee_id": eid, "date": day})
    now = datetime.now(timezone.utc)
    machine = {"machine_punches": log, "machine_branch": branch, "machine_synced_at": now, "biotime_terminal": punches[0]["terminal"]}
    if att and att.get("status") == "on_leave":  # approved leave stays leave — the punches are only shown
        await db.attendance.update_one({"_id": att["_id"]}, {"$set": {**machine, "machine_in": m_in, "machine_out": m_out}})
        return "leave"
    merged = merge_day(att, m_in, m_out)
    if att:
        upd = {**merged, **machine, "updated_at": now, "status": "present" if merged["check_in_time"] or merged["check_out_time"] else att.get("status")}
        if att.get("status") == "punch_rejected" and merged["check_in_time"]:
            upd["status"] = "present"
        if not att.get("location"):
            upd.update({"location": branch, "geo_branch": branch})
        await db.attendance.update_one({"_id": att["_id"]}, {"$set": upd})
        return "updated"
    if not create:  # an after-midnight check-out of a day before this read — its punch-in was never read, don't invent the day
        return "skipped"
    await db.attendance.insert_one({"attendance_id": f"ATT-{day.replace('-', '')}-{uuid.uuid4().hex[:6].upper()}", "employee_id": eid, "date": day,
                                    **merged, **machine, "location": branch, "geo_branch": branch, "geo_status": None, "status": "present",
                                    "source": "biotime", "notes": None if merged["check_in_time"] else "Check-out without check-in (machine)",
                                    "face_match": None, "auto_checked_out": False, "created_at": now, "updated_at": now})
    return "created"


async def _record(state: dict):
    await db.biotime_sync_state.update_one({"key": "last_attempt"}, {"$set": {"key": "last_attempt", **state}}, upsert=True)


async def sync(from_day: Optional[str] = None, to_day: Optional[str] = None) -> dict:
    """Pull the machine punches for [from_day, to_day) (default: the last 2 days, or since the 1st of the month on the very first
    run), store the new ones and rebuild the affected days. Every attempt is written to biotime_sync_state 'last_attempt'."""
    url = _cfg()[0]
    if not url:
        return {"status": "skipped", "reason": "BIOTIME_URL not set on this server"}
    async with _lock:
        now_uae = datetime.now(UAE)
        started = datetime.now(timezone.utc)
        if not from_day:
            first_run = not await db.biotime_sync_state.find_one({"key": "cursor"})
            from_day = now_uae.replace(day=1).date().isoformat() if first_run else (now_uae - timedelta(days=LOOKBACK_DAYS)).date().isoformat()
        to_day = to_day or (now_uae + timedelta(days=1)).date().isoformat()
        base = {"at": started.isoformat(), "server": socket.gethostname()[:40], "from_day": from_day, "to_day": to_day}
        try:
            txns = await fetch_transactions(from_day, to_day)
            touched, n_new = await store_punches(txns, await terminal_map())
            waiting = set()
            for eid in await db[PUNCHES].distinct("employee_id", {"matched": False}):
                if await db.users.find_one({"employee_id": eid}, {"_id": 1}):
                    await db[PUNCHES].update_many({"employee_id": eid}, {"$set": {"matched": True}})
                    touched |= {(eid, d) for d in await db[PUNCHES].distinct("work_day", {"employee_id": eid})}
                else:
                    waiting.add(eid)
            async for g in db[PUNCHES].aggregate([{"$match": {"applied": {"$ne": True}, "matched": True}},  # resumes an interrupted run
                                                  {"$group": {"_id": {"e": "$employee_id", "d": "$work_day"}}}]):
                touched.add((g["_id"]["e"], g["_id"]["d"]))
            outcome: Dict[str, int] = {}
            for eid, day in sorted(touched):
                r = await apply_day(eid, day, create=day >= from_day)
                if r:
                    outcome[r] = outcome.get(r, 0) + 1
            await db.biotime_sync_state.update_one({"key": "cursor"}, {"$set": {"key": "cursor", "last_day": to_day, "at": started.isoformat()}}, upsert=True)
            res = {"status": "success", "fetched": len(txns), "new_punches": n_new, "days_changed": outcome, "waiting_numbers": sorted(waiting)}
            await db.biotime_sync_state.update_one({"key": "last_sync"}, {"$set": {"key": "last_sync", "last_sync_time": now_uae.isoformat(),
                                                                                   "records_synced": n_new, "records_skipped": len(txns) - n_new}}, upsert=True)
            await _record({**base, **res, "error": None})
            return res
        except Exception as e:  # noqa: BLE001
            logger.error("[biotime] sync failed: %s", e)
            await _record({**base, "status": "error", "error": f"{type(e).__name__}: {e}"[:300]})
            return {"status": "error", "error": f"{type(e).__name__}: {e}"[:300]}


COMMON_NAMES = {"MOHAMMED", "MUHAMMED", "MOHAMED", "MOHAMMAD", "MUHAMMAD", "MOHD", "AHAMMED", "AHMED", "AHAMED", "ABDUL", "SYED", "SAYYED", "KUMAR"}


def _tokens(name: str) -> Set[str]:
    return {t for t in re.findall(r"[A-Z]+", (name or "").upper()) if len(t) >= 4 and t not in COMMON_NAMES}


def same_person(a: str, b: str) -> bool:
    """A real name part (not Mohammed / Abdul / Kumar …) in common — or one starting the other (Ashiq ≈ Ashique)."""
    return any(x.startswith(y) or y.startswith(x) for x in _tokens(a) for y in _tokens(b))


async def staff_check() -> dict:
    """Machine staff list vs Nishka One: numbers whose name looks different, and numbers not in Nishka One."""
    emps = await fetch_employees()
    ids = [employee_id_for(e.get("emp_code")) for e in emps]
    users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1})}
    rows = []
    for e in emps:
        eid = employee_id_for(e.get("emp_code"))
        bt = " ".join(x for x in (e.get("first_name"), e.get("last_name")) if x).strip()
        u = users.get(eid)
        status = "missing" if not u else ("ok" if same_person(bt, u.get("name")) else "name_differs")
        rows.append({"machine_no": str(e.get("emp_code")), "employee_id": eid, "machine_name": bt, "nishka_name": (u or {}).get("name"),
                     "inactive": bool(u and u.get("is_active") is False), "status": status})
    rows.sort(key=lambda r: ({"name_differs": 0, "missing": 1, "ok": 2}[r["status"]], r["employee_id"].zfill(6)))
    return {"total": len(rows), "name_differs": sum(r["status"] == "name_differs" for r in rows),
            "missing": sum(r["status"] == "missing" for r in rows), "rows": rows}


async def ensure_indexes():
    try:
        await db[PUNCHES].create_index("txn_id", unique=True)
        await db[PUNCHES].create_index([("employee_id", 1), ("work_day", 1)])
    except Exception as e:  # noqa: BLE001
        logger.warning("[biotime] index create failed: %s", e)
