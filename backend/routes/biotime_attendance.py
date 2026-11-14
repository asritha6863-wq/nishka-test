"""pt.503 — BioTime 9.5 punches → Nishka One attendance (and so the duty-roster attendance match).
pt.504 — the machine number is the person's PUNCH ID (`users.biometric_id`, set by HR / HRMS Excel), not always their
employee ID: a Punch ID set by HR wins; otherwise the machine number = the same employee ID unless that person has another Punch ID.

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
REMAP_DAYS = 62  # a new Punch ID re-files the last ~2 months of machine punches
_lock = asyncio.Lock()

DEFAULT_TERMINAL_MAP = {
    "Abudhabi": "MUSAFFAH", "Abudhabi Hamdan": "HAMDAN", "Office": "HO", "HO": "HO", "KARAMA NEW OFFICE": "HO",
    "KARAMA SHOP": "KARAMA", "Barsha": "BARSHA", "Sharjah safari": "SAFARI MALL", "GRAND MALL-AL QUOZ": "AL QUOZ",
}


NOT_SET = ("BioTime is not connected on this server — {missing} missing. Add them in Render → nishka-backend → Environment "
           "(exact names, no spaces), press Save Changes and wait for the restart.")


def _cfg() -> Tuple[str, str, str]:
    url = (os.environ.get("BIOTIME_URL") or "").strip().rstrip("/")
    if url and not url.lower().startswith(("http://", "https://")):
        url = "http://" + url  # pasted without the protocol
    return url, (os.environ.get("BIOTIME_USERNAME") or "").strip(), (os.environ.get("BIOTIME_PASSWORD") or "").strip()


def missing_cfg() -> List[str]:
    return [k for k, v in zip(("BIOTIME_URL", "BIOTIME_USERNAME", "BIOTIME_PASSWORD"), _cfg()) if not v]


def not_set_msg() -> str:
    m = missing_cfg()
    return NOT_SET.format(missing=", ".join(m) + (" is" if len(m) == 1 else " are"))


def employee_id_for(code) -> str:
    code = str(code or "").strip()
    return code.zfill(3) if code.isdigit() and len(code) < 3 else code


def norm_pid(x) -> str:
    """'036', '36', 36.0 (Excel) → '36'."""
    v = str(x if x is not None else "").strip()
    if v.endswith(".0") and v[:-2].isdigit():
        v = v[:-2]
    return (v.lstrip("0") or "0") if v.isdigit() else v.upper()


async def punch_resolver():
    """→ resolve(machine_no) → employee ID or None (number not linked to anyone yet)."""
    claimed, own = {}, {}
    async for u in db.users.find({"biometric_id": {"$nin": [None, ""]}}, {"_id": 0, "employee_id": 1, "biometric_id": 1}):
        claimed[norm_pid(u["biometric_id"])] = u["employee_id"]
        own[u["employee_id"]] = norm_pid(u["biometric_id"])
    ids = set(await db.users.distinct("employee_id"))

    def resolve(code) -> Optional[str]:
        k = norm_pid(code)
        if not k:
            return None
        if k in claimed:
            return claimed[k]
        eid = employee_id_for(code)
        return eid if eid in ids and own.get(eid, k) == k else None
    return resolve


async def punch_id_owner(pid: str, exclude: str = "") -> Optional[dict]:
    k = norm_pid(pid)
    async for u in db.users.find({"biometric_id": {"$nin": [None, ""]}, "employee_id": {"$ne": exclude}}, {"_id": 0, "employee_id": 1, "name": 1, "biometric_id": 1}):
        if norm_pid(u["biometric_id"]) == k:
            return u
    return None


async def set_punch_ids(links: List[dict], by: str = "") -> dict:
    """HR links: [{employee_id, punch_id}] ('' clears). One Punch ID belongs to one person — it is taken off anyone else."""
    done, errors = [], []
    for ln in links:
        eid, pid = str(ln.get("employee_id") or "").strip(), norm_pid(ln.get("punch_id"))
        pid = "" if pid == "0" else pid
        if not await db.users.find_one({"employee_id": eid}, {"_id": 1}):
            errors.append({"employee_id": eid, "punch_id": pid, "error": "employee not found"})
            continue
        other = await punch_id_owner(pid, exclude=eid) if pid else None
        if other:
            await db.users.update_one({"employee_id": other["employee_id"]}, {"$set": {"biometric_id": None}})
        await db.users.update_one({"employee_id": eid}, {"$set": {"biometric_id": pid or None, "biometric_id_by": by, "biometric_id_at": datetime.now(timezone.utc).isoformat()}})
        done.append({"employee_id": eid, "punch_id": pid or None, "taken_from": f"{other['employee_id']} {other.get('name') or ''}".strip() if other else None})
    try:
        from routes.users import _bump_users_cache
        _bump_users_cache()
    except Exception:  # noqa: BLE001
        pass
    return {"linked": done, "errors": errors, "moved": await remap() if done else {"punches": 0, "days": 0}}


async def remap() -> dict:
    """Re-file stored punches whose Punch ID now points at someone else; both people's days are rebuilt."""
    resolve = await punch_resolver()
    since = (datetime.now(UAE) - timedelta(days=REMAP_DAYS)).date().isoformat()
    touched, moved, wrong = set(), 0, {}
    async for g in db[PUNCHES].aggregate([{"$match": {"work_day": {"$gte": since}}},
                                          {"$group": {"_id": {"c": "$emp_code", "e": "$employee_id", "d": "$work_day"}, "n": {"$sum": 1}}}]):
        c, e, d = g["_id"]["c"], g["_id"]["e"], g["_id"]["d"]
        to = resolve(c)
        if to == e:
            continue
        wrong.setdefault(c, to)
        moved += g["n"]
        if e:
            touched.add((e, d))
        if to:
            touched.add((to, d))
    for c, to in wrong.items():
        await db[PUNCHES].update_many({"emp_code": c, "work_day": {"$gte": since}}, {"$set": {"employee_id": to, "matched": bool(to), "applied": False}})
    for e, d in sorted(touched):
        await apply_day(e, d)
    return {"punches": moved, "days": len(touched)}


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


def remap_soon():
    """After a Punch ID changes on a profile: re-file that person's machine punches in the background."""
    async def _run():
        try:
            await remap()
        except Exception as e:  # noqa: BLE001
            logger.warning("[biotime] remap failed: %s", e)
    asyncio.get_running_loop().create_task(_run())


async def check_punch_id(pid, employee_id: str) -> Optional[str]:
    """→ normalised Punch ID, or HTTP-400 text when another person already has it."""
    k = norm_pid(pid)
    if not k:
        return None
    other = await punch_id_owner(k, exclude=employee_id)
    if other:
        raise ValueError(f"Punch ID {k} already belongs to {other['employee_id']} {other.get('name') or ''}".strip())
    return k


async def store_punches(txns: List[dict], tmap: Dict[str, str]) -> Tuple[Set[Tuple[str, str]], int]:
    """Save new machine punches; → (the (employee_id, work_day) pairs that changed, how many punches were new)."""
    ids = [t.get("id") for t in txns if t.get("id") is not None]
    have = set(await db[PUNCHES].distinct("txn_id", {"txn_id": {"$in": ids}})) if ids else set()
    resolve = await punch_resolver()
    new, touched = [], set()
    for t in txns:
        if t.get("id") in have or t.get("id") is None:
            continue
        try:
            local = datetime.strptime(str(t.get("punch_time")), "%Y-%m-%d %H:%M:%S").replace(tzinfo=UAE)
            state = int(str(t.get("punch_state", "0")).strip() or 0)
        except (TypeError, ValueError):
            continue
        code = str(t.get("emp_code") or "").strip()
        if not code:
            continue
        eid = resolve(code)
        day = work_day(local, state)
        new.append({"txn_id": t["id"], "emp_code": code, "employee_id": eid, "bt_name": " ".join(x for x in (t.get("first_name"), t.get("last_name")) if x),
                    "punch_at": local.astimezone(timezone.utc), "local": local.strftime("%Y-%m-%d %H:%M"), "work_day": day, "state": 1 if state == 1 else 0,
                    "terminal": t.get("terminal_alias") or "", "branch": branch_for(t.get("terminal_alias"), tmap), "verify": t.get("verify_type_display") or "",
                    "matched": bool(eid), "applied": False, "stored_at": datetime.now(timezone.utc)})
        if eid:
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


async def _clear_machine(eid: str, day: str) -> Optional[str]:
    """No machine punches left for this person-day (they were someone else's) → back to the app's own times, or gone."""
    att = await db.attendance.find_one({"employee_id": eid, "date": day})
    if not att or "machine_punches" not in att:
        return None
    if att.get("source") == "biotime" and not att.get("app_in") and not att.get("app_out"):
        await db.attendance.delete_one({"_id": att["_id"]})
        return "removed"
    merged = merge_day(att, None, None)
    await db.attendance.update_one({"_id": att["_id"]}, {"$set": {**merged, "updated_at": datetime.now(timezone.utc)},
                                                         "$unset": {"machine_punches": "", "machine_branch": "", "machine_synced_at": "", "biotime_terminal": ""}})
    return "cleared"


async def _apply_day(eid: str, day: str, create: bool = True) -> Optional[str]:
    punches = await db[PUNCHES].find({"employee_id": eid, "work_day": day}, {"_id": 0}).sort("punch_at", 1).to_list(200)
    if not punches:
        return await _clear_machine(eid, day)
    if not await db.users.find_one({"employee_id": eid}, {"_id": 1}):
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
    if missing_cfg():
        err = not_set_msg()
        await _record({"at": datetime.now(timezone.utc).isoformat(), "server": socket.gethostname()[:40], "status": "error", "error": err})
        return {"status": "error", "error": err}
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
            await remap()  # new Punch IDs / newly added staff → their waiting punches move to them
            waiting = set(await db[PUNCHES].distinct("emp_code", {"employee_id": None}))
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


COMMON_NAMES = {"MOHAMMED", "MUHAMMED", "MOHAMED", "MOHAMMAD", "MUHAMMAD", "MOHD", "AHAMMED", "AHMED", "AHAMED", "ABDUL", "SYED", "SAYYED", "KUMAR", "HUSSAIN", "FATHIMA"}


def _tokens(name: str) -> Set[str]:
    return {t for t in re.findall(r"[A-Z]+", (name or "").upper()) if len(t) >= 4 and t not in COMMON_NAMES}


def same_person(a: str, b: str) -> bool:
    """A real name part (not Mohammed / Abdul / Kumar …) in common — or one starting the other (Ashiq ≈ Ashique)."""
    return any(x.startswith(y) or y.startswith(x) for x in _tokens(a) for y in _tokens(b))


def _suggest(machine_no: str, machine_name: str, users: List[dict]) -> Optional[dict]:
    ta, best = _tokens(machine_name), []
    for u in users:
        score = sum(1 for x in ta for y in _tokens(u.get("name")) if x.startswith(y) or y.startswith(x))
        if score:
            gap = abs(int(u["employee_id"]) - int(machine_no)) if u["employee_id"].isdigit() and machine_no.isdigit() else 999
            best.append((score, gap, u))
    if not best:
        return None
    best.sort(key=lambda b: (-b[0], b[1]))
    score, gap, u = best[0]
    sure = u.get("is_active") is not False and (score >= 2 or (len(best) == 1 and gap <= 3)) and not (len(best) > 1 and best[1][0] == score)
    return {"employee_id": u["employee_id"], "name": u.get("name"), "active": u.get("is_active") is not False, "sure": sure}


async def staff_check() -> dict:
    """Machine staff list vs Nishka One: who each Punch ID lands on, names that look different, numbers linked to nobody."""
    emps = await fetch_employees()
    resolve = await punch_resolver()
    users = await db.users.find({"is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1, "biometric_id": 1}).to_list(5000)
    by_id = {u["employee_id"]: u for u in users}
    rows = []
    for e in emps:
        no = str(e.get("emp_code") or "").strip()
        bt = " ".join(x for x in (e.get("first_name"), e.get("last_name")) if x).strip()
        eid = resolve(no)
        u = by_id.get(eid) if eid else None
        linked = bool(u and u.get("biometric_id") and norm_pid(u["biometric_id"]) == norm_pid(no))
        status = "missing" if not u else ("linked" if linked else ("ok" if same_person(bt, u.get("name")) else "name_differs"))
        rows.append({"machine_no": no, "machine_name": bt, "employee_id": eid, "nishka_name": (u or {}).get("name"), "linked": linked,
                     "inactive": bool(u and u.get("is_active") is False), "status": status,
                     "suggestion": _suggest(no, bt, users) if status in ("missing", "name_differs") else None})
    order = {"name_differs": 0, "missing": 1, "linked": 2, "ok": 3}
    rows.sort(key=lambda r: (order[r["status"]], r["machine_no"].zfill(6)))
    return {"total": len(rows), "name_differs": sum(r["status"] == "name_differs" for r in rows), "missing": sum(r["status"] == "missing" for r in rows),
            "linked": sum(r["status"] == "linked" for r in rows), "sure_suggestions": sum(1 for r in rows if (r["suggestion"] or {}).get("sure")), "rows": rows}


_EMP_HEAD = ("employee id", "employee code", "emp id", "employee no", "employee number", "staff id", "emp no", "empid", "employeeid")
_PUNCH_HEAD = ("punch", "biometric", "machine", "device", "attendance id", "finger", "bio id", "enroll", "card")


def read_sheet(content: bytes, filename: str) -> Tuple[List[str], List[List[str]]]:
    """First sheet of an HRMS export → (header, rows). The header is the first row that names an ID column."""
    import io
    import pandas as pd
    raw = pd.read_csv(io.BytesIO(content), header=None, dtype=str) if filename.lower().endswith(".csv") else pd.read_excel(io.BytesIO(content), header=None, dtype=str)
    raw = raw.fillna("")
    rows = [[str(c).strip() for c in r] for r in raw.values.tolist()]
    for i, r in enumerate(rows[:15]):
        low = " | ".join(c.lower() for c in r)
        if any(h in low for h in _EMP_HEAD + _PUNCH_HEAD) or ("id" in low and "name" in low):
            return r, [x for x in rows[i + 1:] if any(x)]
    return (rows[0], [x for x in rows[1:] if any(x)]) if rows else ([], [])


def guess_columns(header: List[str]) -> Tuple[Optional[int], Optional[int]]:
    low = [h.lower() for h in header]
    punch = next((i for i, h in enumerate(low) if any(k in h for k in _PUNCH_HEAD)), None)
    emp = next((i for i, h in enumerate(low) if i != punch and any(k in h for k in _EMP_HEAD)), None)
    if emp is None:
        emp = next((i for i, h in enumerate(low) if i != punch and ("id" in h or "code" in h or h in ("emp", "no"))), None)
    return emp, punch


async def sheet_links(header: List[str], rows: List[List[str]], emp_col: int, punch_col: int) -> List[dict]:
    """Rows of the sheet → [{employee_id, punch_id, nishka_name, machine_name, status}] (status ok / unknown_employee / no_punch_id)."""
    names = {}
    async for g in db[PUNCHES].aggregate([{"$group": {"_id": "$emp_code", "n": {"$first": "$bt_name"}}}]):
        names[norm_pid(g["_id"])] = g["n"]
    out = []
    for r in rows:
        if max(emp_col, punch_col) >= len(r):
            continue
        raw_e, pid = r[emp_col].strip(), norm_pid(r[punch_col])
        if not raw_e:
            continue
        eid = raw_e[:-2] if raw_e.endswith(".0") else raw_e
        u = await db.users.find_one({"employee_id": {"$in": list({eid, employee_id_for(eid)})}}, {"_id": 0, "employee_id": 1, "name": 1})
        out.append({"employee_id": (u or {}).get("employee_id") or eid, "punch_id": pid, "nishka_name": (u or {}).get("name"),
                    "machine_name": names.get(pid), "status": "unknown_employee" if not u else ("no_punch_id" if not pid or pid == "0" else "ok")})
    return out


async def ensure_indexes():
    try:
        await db[PUNCHES].create_index("txn_id", unique=True)
        await db[PUNCHES].create_index([("employee_id", 1), ("work_day", 1)])
        await db[PUNCHES].create_index("emp_code")
    except Exception as e:  # noqa: BLE001
        logger.warning("[biotime] index create failed: %s", e)
