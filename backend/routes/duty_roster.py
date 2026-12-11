"""pt.414 — Duty Roster: store managers plan day-by-day duties (3–14 days) for their store, the Store Director
approves → published (app "My Duty" + WhatsApp). Changes to a published roster need a reason per staff and go
Store Director → HR / owner before they apply. Every applied change is kept per staff (owner's "changed how
often" view). Daily 8 pm WhatsApp reminder of tomorrow's duty."""
import asyncio
import logging
import os
import uuid
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone, date
from typing import Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from database import db
from helpers.branch_scope import normalize_branch, branch_spellings

router = APIRouter(prefix="/api/duty-roster", tags=["duty-roster"])
logger = logging.getLogger(__name__)

ROSTERS, CHANGES, HISTORY, SETTINGS, REMINDER_LOG = "duty_rosters", "duty_roster_changes", "duty_roster_history", "duty_roster_settings", "duty_roster_reminder_log"
OWNER_IDS = {"007", "superadmin"}
DEFAULT_HR = ["110", "007"]
MAKER_DESIGNATIONS = ("DEPUTY MANAGER-SALES", "ASSISTANT MANAGER-RETAIL SALES", "MANAGER")
APPROVER_DESIGNATIONS = ("STORE DIRECTOR",)
DOW = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
OFF, LEAVE = "OFF", "LEAVE"
MAX_DAYS = 14
# pt.535 — every change to an approved roster carries one of these
REASON_TYPES = {"medical": "Medical", "family_emergency": "Family emergency", "approved_leave": "Approved leave", "swap": "Swap", "store_need": "Store need"}


def _reason_type(v: Optional[str]) -> str:
    v = str(v or "").strip().lower().replace(" ", "_").replace("-", "_")
    return v if v in REASON_TYPES else ""


def history_type(row: dict) -> str:
    """Older history rows have no reason_type: swaps / leave are known from `kind`, the rest count as Store need."""
    return row.get("reason_type") or {"swap": "swap", "leave": "approved_leave"}.get(row.get("kind") or "", "store_need")


def _rev_update(doc: dict, cells: List[tuple], base_set: dict, inc: int = 0) -> dict:
    """pt.535 — a change applied to the live week (cover / swap / leave) is copied into a pending edit too, so approving that edit never undoes it."""
    upd: dict = {"$set": dict(base_set)}
    if doc.get("revision"):
        for eid, d, code in cells:
            if code:
                upd["$set"][f"revision.entries.{eid}.{d}"] = code
            else:
                upd.setdefault("$unset", {})[f"revision.entries.{eid}.{d}"] = ""
    if inc:
        upd["$inc"] = {"version": 1, "change_count": inc}
    return upd


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uae_today() -> date:
    return (datetime.now(timezone.utc) + timedelta(hours=4)).date()


def _d(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def _nice(s: str) -> str:
    dt = _d(s)
    return dt.strftime("%a %d/%m")


# ───────────────────────── settings / roles ─────────────────────────
DEFAULT_BLOCKED = ("sat", "sun")   # pt.634 — owner's rule: no weekly off on Saturday and Sunday; Friday is allowed


async def open_friday_634() -> bool:
    """pt.634 — the saved setting (Fri + Sat + Sun) becomes Saturday + Sunday, once; what HR sets in Settings afterwards stays."""
    got = await db[SETTINGS].update_one({"_id": "settings", "friday_open_634": {"$ne": True}},
                                        {"$set": {"off_blocked_days": list(DEFAULT_BLOCKED), "friday_open_634": True, "updated_at": _now(), "updated_by": "system (pt.634)"}})
    return bool(got.modified_count)


async def get_settings() -> dict:
    doc = await db[SETTINGS].find_one({"_id": "settings"}, {"_id": 0})
    if doc:
        return doc
    # seed from designations: makers = store managers, approvers = store directors (owner / HR can fix in Settings)
    roles: Dict[str, dict] = {}
    async for u in db.users.find({"is_active": {"$ne": False}, "branch_id": {"$nin": [None, "", "HO"]}},
                                 {"_id": 0, "employee_id": 1, "designation": 1, "branch_id": 1}):
        b = normalize_branch(u.get("branch_id") or "")
        des = (u.get("designation") or "").upper()
        r = roles.setdefault(b, {"makers": [], "approvers": []})
        if des in MAKER_DESIGNATIONS:
            r["makers"].append(u["employee_id"])
        elif des in APPROVER_DESIGNATIONS:
            r["approvers"].append(u["employee_id"])
    doc = {"store_roles": roles, "hr_approvers": DEFAULT_HR, "off_blocked_days": list(DEFAULT_BLOCKED), "friday_open_634": True, "min_weekly_off": 1,
           "max_off_share": 0.34, "reminder_time_uae": "20:00", "reminder_enabled": True, "notify_whatsapp": True,
           "attendance_alerts_enabled": True, "attendance_alert_morning": "09:00", "attendance_alert_live": "11:00", "late_repeat_threshold": 3, "swap_nudge_hours": 24, "suggest_weekly_off": True, "updated_at": _now()}
    await db[SETTINGS].update_one({"_id": "settings"}, {"$setOnInsert": doc}, upsert=True)
    return doc


async def _user(eid: str) -> dict:
    return await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "password": 0}) or {}


# pt.420 — QA test accounts (is_test_account) only appear in roster staff lists when a test account is the one acting
_TEST_SCOPE: ContextVar[bool] = ContextVar("duty_roster_test_scope", default=False)


async def role_of(eid: str) -> dict:
    u = await _user(eid)
    if not u:
        raise HTTPException(404, "Unknown employee")
    _TEST_SCOPE.set(bool(u.get("is_test_account")))
    s = await get_settings()
    role = (u.get("role") or "").lower()
    is_owner = eid in OWNER_IDS or role == "superadmin" or bool(u.get("is_admin"))
    is_hr = eid in (s.get("hr_approvers") or []) or role == "hr"
    own = normalize_branch(u.get("branch_id") or "")
    des = (u.get("designation") or "").upper()
    makers = sorted(b for b, r in (s.get("store_roles") or {}).items() if eid in (r.get("makers") or []))
    # Portal Access → Duty Roster = planning authority for the user's portal branches (or own store)
    if "duty-roster" in [str(x) for x in (u.get("portal_access") or [])] and not is_owner:
        scope = [normalize_branch(b) for b in (u.get("portal_branches") or []) if b] or [own]
        makers = sorted(set(makers) | {b for b in scope if b and b != "HO"})
    approvers = sorted(b for b, r in (s.get("store_roles") or {}).items() if eid in (r.get("approvers") or []))
    # pt.444 — the store's own manager plans and its Store Director approves automatically (by designation), no list needed
    if own and own != "HO":
        if des in MAKER_DESIGNATIONS and own not in makers:
            makers = sorted(set(makers) | {own})
        if des in APPROVER_DESIGNATIONS and own not in approvers:
            approvers = sorted(set(approvers) | {own})
    # pt.487 — a Store Director's "Assigned Branches" (Employee Management) are their stores here too
    if role in ("director", "cluster_director", "zonal_director"):
        approvers = sorted(set(approvers) | {normalize_branch(b) for b in (u.get("assigned_branches") or []) if b and normalize_branch(b) != "HO"})
    # pt.445 — Branch Management: the branch's Manager plans it, its Director approves it (so a new store works at once)
    for b, m in (await _branch_masters()).items():
        if m["manager_id"] == eid and b not in makers:
            makers = sorted(set(makers) | {b})
        if m["director_id"] == eid and b not in approvers:
            approvers = sorted(set(approvers) | {b})
    return {"employee_id": eid, "name": u.get("name"), "branch": own, "is_owner": is_owner, "is_hr": is_hr,
            "maker_stores": makers, "approver_stores": approvers, "view_all": is_owner or is_hr,
            "can_plan": is_owner or is_hr or bool(makers), "can_approve": is_owner or is_hr or bool(approvers), "can_hr_approve": is_owner or is_hr, "settings": s}


def _can_view(r: dict, branch: str) -> bool:
    return r["view_all"] or branch in r["maker_stores"] or branch in r["approver_stores"]


def _can_plan(r: dict, branch: str) -> bool:
    """pt.444 — store manager of the store, HR, or the owner (007)."""
    return r["is_owner"] or r["is_hr"] or branch in r["maker_stores"]


def _can_approve(r: dict, branch: str) -> bool:
    """pt.444 — Store Director (store head) of the store, HR, or the owner (007)."""
    return r["is_owner"] or r["is_hr"] or branch in r["approver_stores"]


async def _approver_ids(branch: str, s: dict) -> list:
    """Who is told a roster waits for approval: the store's directors (+ HR when the store has none)."""
    ids = list((s.get("store_roles") or {}).get(branch, {}).get("approvers") or [])
    async for u in db.users.find({"is_active": {"$ne": False}, "branch_id": _branch_q(branch), "designation": {"$in": list(APPROVER_DESIGNATIONS)}}, {"_id": 0, "employee_id": 1}):
        if u["employee_id"] not in ids:
            ids.append(u["employee_id"])
    d = ((await _branch_masters()).get(branch) or {}).get("director_id")  # pt.445 — Branch Management → Director
    if d and d not in ids:
        ids.append(d)
    if not ids:
        ids = list(s.get("hr_approvers") or DEFAULT_HR)
    return ids


def _branch_q(branch: str) -> dict:
    """pt.445 — match a users.branch_id under every spelling the store is known by (static map + Branch-Management aliases)."""
    import re as _re
    return {"$regex": "^(" + "|".join(_re.escape(x) for x in branch_spellings(branch)) + ")$", "$options": "i"}


async def _branch_masters() -> Dict[str, dict]:
    """pt.445 — ACTIVE stores from Branch Management: canonical name → {manager_id, director_id} (HO excluded)."""
    out: Dict[str, dict] = {}
    async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1, "metadata": 1}):
        b = normalize_branch(m.get("value") or "")
        if b and b != "HO":
            meta = m.get("metadata") or {}
            out[b] = {"manager_id": (meta.get("manager_id") or "").strip(), "director_id": (meta.get("director_id") or "").strip()}
    return out


async def _all_stores(s: Optional[dict] = None) -> List[str]:
    """pt.445 — every store the roster knows: Branch Management (active) is the source of truth; without it, Settings / staff branches."""
    s = s or await get_settings()
    stores = set((await _branch_masters()).keys())
    if not stores:
        stores = {normalize_branch(b) for b in (s.get("store_roles") or {}).keys()}
    if not stores:
        stores = {normalize_branch(b) for b in await db.users.distinct("branch_id", {"is_active": {"$ne": False}}) if b}
    stores.discard("HO"); stores.discard("")
    return sorted(stores)


async def _shifts() -> List[dict]:
    rows = await db.shifts.find({"is_active": {"$ne": False}}, {"_id": 0}).to_list(100)
    return rows


async def _shifts_for(store: str, used=()) -> List[dict]:
    """pt.560 — the store's own shift list (Shift Master 'stores'); stores without one use the general shifts. Codes already used in the
    roster but not in the list come last as legacy (shown, not offered). The store prefix 'KARAMA — ' is dropped from the names."""
    rows = await _shifts()
    st = normalize_branch(store or "")
    own = [s for s in rows if st in (s.get("stores") or [])]
    base = sorted(own or [s for s in rows if not s.get("stores")], key=lambda s: int(s.get("order") or 0))   # stable: general shifts keep their order
    ids = {s["shift_id"] for s in base}
    pre = f"{st} — "
    out = [{**s, "name": s["name"][len(pre):] if str(s.get("name") or "").startswith(pre) else s.get("name")} for s in base]
    used = set(used or ())
    return out + [{**s, "legacy": True, "name": f"{s.get('name')} (old)"} for s in rows if s["shift_id"] in used and s["shift_id"] not in ids]


def _used_codes(entries: dict) -> set:
    return {c for row in (entries or {}).values() for c in (row or {}).values() if c}


def _code_label(code: str, shifts: Dict[str, dict]) -> str:
    if code == OFF:
        return "Weekly off"
    if code == LEAVE:
        return "Leave"
    sh = shifts.get(code)
    if not sh:
        return code or "—"
    slots = " & ".join(f"{s.get('start')}–{s.get('end')}" for s in (sh.get("slots") or []))
    return f"{str(sh.get('name') or '').split(' — ', 1)[-1]} {slots}".strip()   # pt.560 — 'KARAMA — SPLIT SHIFT' → 'SPLIT SHIFT'


async def _staff(branch: str) -> List[dict]:
    q: dict = {"is_active": {"$ne": False}, "branch_id": _branch_q(branch)}
    if not _TEST_SCOPE.get():
        q["is_test_account"] = {"$ne": True}
    rows = await db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1}).to_list(200)
    rows.sort(key=lambda x: ((x.get("designation") or ""), x.get("name") or ""))
    wo = await _weekly_offs([x["employee_id"] for x in rows])
    for x in rows:
        w = wo.get(x["employee_id"])
        x["weekly_off"] = w.get("dow") if w else None
        x["weekly_off_set_by"] = w.get("set_by_name") if w else None
    return rows


async def _scope_q() -> dict:
    """pt.422 — same rule as the weekly-off draft sync: a QA test account only works with test-created rosters, real users never see QA ones."""
    test_ids = sorted(x["employee_id"] for x in await db.users.find({"is_test_account": True}, {"_id": 0, "employee_id": 1}).to_list(50))
    return {"created_by": {"$in": test_ids}} if _TEST_SCOPE.get() else {"created_by": {"$nin": test_ids}}


# pt.420 — fixed weekly off per employee: set once by the store manager / Store Director, changed only by HR (with a reason)
WEEKLY_OFF = "duty_roster_weekly_off"


async def _weekly_offs(eids: List[str]) -> Dict[str, dict]:
    rows = await db[WEEKLY_OFF].find({"employee_id": {"$in": eids}, "dow": {"$ne": None}}, {"_id": 0}).to_list(500)
    return {x["employee_id"]: x for x in rows}


def _apply_weekly_off(entries: Dict[str, Dict[str, str]], wo: Dict[str, dict], days: List[str]) -> int:
    """Pre-fill OFF on each employee's fixed weekly-off day (drops OFFs copied onto other days). Returns cells set."""
    n = 0
    for eid, w in wo.items():
        row = entries.setdefault(eid, {})
        for d in days:
            if row.get(d) == OFF and DOW[_d(d).weekday()] != w["dow"]:
                del row[d]
        for d in days:
            if DOW[_d(d).weekday()] == w["dow"] and row.get(d) != LEAVE:
                row[d] = OFF
                n += 1
    return n


async def _leave_days(eids: List[str], days: List[str]) -> Dict[str, set]:
    out: Dict[str, set] = {}
    async for lr in db.leave_requests.find({"employee_id": {"$in": eids}, "status": "approved", "start_date": {"$lte": days[-1]}, "end_date": {"$gte": days[0]}},
                                           {"_id": 0, "employee_id": 1, "start_date": 1, "end_date": 1}):
        try:
            a, b = _d(str(lr["start_date"])[:10]), _d(str(lr["end_date"])[:10])
        except Exception:  # noqa: BLE001
            continue
        for dsi in days:
            if a <= _d(dsi) <= b:
                out.setdefault(lr["employee_id"], set()).add(dsi)
    return out


async def _force_leave(entries: Dict[str, Dict[str, str]], staff_ids: List[str], days: List[str]) -> Dict[str, set]:
    """pt.417 — approved leave always lands as LEAVE on the roster (never a shift on a holiday)."""
    leave = await _leave_days(staff_ids, days)
    for eid, dates in leave.items():
        row = entries.setdefault(eid, {})
        for d in dates:
            row[d] = LEAVE
    return leave



async def validate(branch: str, days: List[str], entries: Dict[str, Dict[str, str]], settings: dict) -> dict:
    """errors block saving (weekly off on a blocked day); warnings are shown but allowed."""
    errors, warnings = [], []
    staff = await _staff(branch)
    names = {s["employee_id"]: s.get("name") or s["employee_id"] for s in staff}
    wo_day = {s["employee_id"]: s.get("weekly_off") for s in staff if s.get("weekly_off")}
    blocked = set(settings.get("off_blocked_days") or [])
    leave = await _leave_days(list(names), days)
    off_per_day: Dict[str, int] = {d: 0 for d in days}
    for eid, name in names.items():
        row = entries.get(eid) or {}
        offs = [d for d in days if row.get(d) == OFF]
        for d in offs:
            off_per_day[d] += 1
            if DOW[_d(d).weekday()] in blocked:
                errors.append({"employee_id": eid, "date": d, "msg": f"{name}: weekly off on {_nice(d)} is not allowed ({_d(d).strftime('%A')}s are blocked)"})
        if len(days) >= 7 and len(offs) < int(settings.get("min_weekly_off") or 1):
            warnings.append({"employee_id": eid, "msg": f"{name}: no weekly off in this period"})
        for d in days:
            if wo_day.get(eid) and DOW[_d(d).weekday()] == wo_day[eid] and row.get(d) and row.get(d) not in (OFF, LEAVE):
                warnings.append({"employee_id": eid, "date": d, "kind": "wo_override", "msg": f"{name}: on duty on their weekly off ({_d(d).strftime('%A')} {_nice(d)[4:]})" + (" — no other off this week" if not offs else "")})
        for d in sorted(leave.get(eid, set())):
            if row.get(d) and row.get(d) not in (LEAVE, OFF):
                warnings.append({"employee_id": eid, "date": d, "msg": f"{name}: on approved leave {_nice(d)} but a shift is assigned"})
        missing = [d for d in days if not row.get(d)]
        if missing and len(missing) < len(days):
            warnings.append({"employee_id": eid, "msg": f"{name}: {len(missing)} day(s) without a duty"})
    share = float(settings.get("max_off_share") or 0.34)
    for d, n in off_per_day.items():
        if names and n / len(names) > share and n >= 2:
            warnings.append({"date": d, "msg": f"{n} of {len(names)} staff are off on {_nice(d)}"})
    cov = coverage(days, entries, list(names), int((settings.get("min_headcount") or {}).get(branch) or 0))
    for d in days:
        c = cov["days"][d]
        if c["thin"]:
            warnings.append({"date": d, "kind": "thin", "msg": f"Thin coverage on {_nice(d)}: {c['on_duty']} on duty — {c['why']}"})
    return {"errors": errors, "warnings": warnings, "leave_days": {k: sorted(v) for k, v in leave.items()}, "coverage": cov}


THIN_SHARE = 0.6  # pt.419 — a day is "thin" under 60 % of the roster's busiest day (or under the store's minimum headcount)


def coverage(days: List[str], entries: Dict[str, Dict[str, str]], staff_ids: List[str], min_headcount: int = 0) -> dict:
    per: Dict[str, dict] = {}
    for d in days:
        by_shift: Dict[str, int] = {}
        off = leave = 0
        for eid in staff_ids:
            c = (entries.get(eid) or {}).get(d)
            if not c:
                continue
            if c == OFF:
                off += 1
            elif c == LEAVE:
                leave += 1
            else:
                by_shift[c] = by_shift.get(c, 0) + 1
        per[d] = {"on_duty": sum(by_shift.values()), "off": off, "leave": leave, "by_shift": by_shift, "thin": False, "why": ""}
    busiest = max((c["on_duty"] for c in per.values()), default=0)
    for d, c in per.items():
        if busiest and c["on_duty"] < busiest * THIN_SHARE:
            c["thin"], c["why"] = True, f"under {int(THIN_SHARE * 100)}% of the busiest day ({busiest})"
        if min_headcount and c["on_duty"] < min_headcount:
            c["thin"], c["why"] = True, (c["why"] + " and " if c["why"] else "") + f"below the store minimum of {min_headcount}"
    return {"days": per, "busiest": busiest, "min_headcount": min_headcount, "thin_share": THIN_SHARE}


# ───────────────────────── notifications ─────────────────────────
async def _wa(eid: str, text: str, kind: str) -> None:
    try:
        s = await get_settings()
        if not s.get("notify_whatsapp", True):
            return
        from routes.otp_auth import _choose_otp_mobile
        from routes.whatsapp_service import send_whatsapp_text
        u = await _user(eid)
        mob, _ch = _choose_otp_mobile(u) if u else (None, None)
        if not mob:
            return
        await send_whatsapp_text(mob, text.replace("\n", " "), context={"employee_id": eid, "kind": kind})
    except Exception as e:  # noqa: BLE001
        logger.warning("[duty-roster] whatsapp to %s failed: %s", eid, e)


async def _qa_blocked(eid: str) -> bool:
    """pt.535 — what a QA test account does only ever reaches QA test accounts (the preview shares the live database)."""
    return _TEST_SCOPE.get() and not await db.users.find_one({"employee_id": str(eid), "is_test_account": True}, {"_id": 1})


async def _ask(kind: str, ref: str, approver: str, title: str, body: str, sub: str = "", ref_type: str = "duty_roster", notif: str = "duty_roster_approval") -> None:
    """pt.508 — approval requests go through the approval engine: WhatsApp once (24 h one-tap link), e-mail buttons, e-mail reminders."""
    if await _qa_blocked(approver):
        return
    try:
        from routes import approval_engine
        s = await get_settings()
        await approval_engine.request(kind, ref, approver, head=title, lead=body, notif_type=notif, reference_type=ref_type, reference_id=ref, sub=sub, whatsapp=s.get("notify_whatsapp", True))
    except Exception as e:  # noqa: BLE001
        logger.warning("[duty-roster] approval request to %s failed: %s", approver, e)


async def _notify(eid: str, title: str, body: str, kind: str, wa: bool = True) -> None:
    if await _qa_blocked(eid):
        return
    try:
        from helpers.notifications import create_notification
        await create_notification(title, body, kind, recipient_employee_id=eid, reference_type="duty_roster")
    except Exception:  # noqa: BLE001
        pass
    if wa:
        await _wa(eid, f"{title} — {body}", kind)


def _week_text(eid: str, roster: dict, shifts: Dict[str, dict]) -> str:
    row = (roster.get("entries") or {}).get(eid) or {}
    parts = []
    for d in roster["days"]:
        code = row.get(d) or "—"
        if code == OFF:
            parts.append(f"{_nice(d)}: OFF")
        elif code == LEAVE:
            parts.append(f"{_nice(d)}: Leave")
        elif code in shifts:
            sh = shifts[code]
            parts.append(f"{_nice(d)}: " + " & ".join(f"{s.get('start')}-{s.get('end')}" for s in (sh.get("slots") or [])))
        else:
            parts.append(f"{_nice(d)}: {code}")
    return " | ".join(parts)


async def _announce(roster: dict, changed_only: Optional[set] = None, headline: str = "Duty roster published") -> int:
    shifts = {s["shift_id"]: s for s in await _shifts()}
    sent = 0
    for eid in (roster.get("entries") or {}):
        if changed_only is not None and eid not in changed_only:
            continue
        txt = _week_text(eid, roster, shifts)
        if not txt:
            continue
        await _notify(eid, f"{headline} · {roster['branch']} {_nice(roster['date_from'])}–{_nice(roster['date_to'])}", txt, "duty_roster")
        sent += 1
    return sent


# ───────────────────────── models ─────────────────────────
class RosterIn(BaseModel):
    employee_id: str
    branch: str
    date_from: str
    days: int = 7
    entries: Dict[str, Dict[str, str]] = {}
    copy_from: Optional[str] = None
    notes: Optional[str] = ""


class EntriesIn(BaseModel):
    employee_id: str
    entries: Dict[str, Dict[str, str]]
    notes: Optional[str] = None
    reason_type: Optional[str] = None


class ActIn(BaseModel):
    employee_id: str
    reason: Optional[str] = ""
    reason_type: Optional[str] = None  # pt.535 — required when an approved week is edited


class ChangeItem(BaseModel):
    employee_id: str
    date: str
    to_code: str
    reason: str


class ChangeIn(BaseModel):
    employee_id: str
    items: List[ChangeItem]


class SettingsIn(BaseModel):
    employee_id: str
    store_roles: Optional[Dict[str, dict]] = None
    hr_approvers: Optional[List[str]] = None
    off_blocked_days: Optional[List[str]] = None
    min_weekly_off: Optional[int] = None
    max_off_share: Optional[float] = None
    reminder_time_uae: Optional[str] = None
    reminder_enabled: Optional[bool] = None
    notify_whatsapp: Optional[bool] = None
    attendance_alerts_enabled: Optional[bool] = None
    attendance_alert_morning: Optional[str] = None
    attendance_alert_live: Optional[str] = None
    late_repeat_threshold: Optional[int] = None
    swap_nudge_hours: Optional[int] = None
    min_headcount: Optional[Dict[str, int]] = None
    suggest_weekly_off: Optional[bool] = None
    wo_nudge_enabled: Optional[bool] = None  # pt.445 — Monday weekly-off reminder to store managers
    wo_nudge_time_uae: Optional[str] = None
    edit_digest_enabled: Optional[bool] = None  # pt.445 — Monday roster-edit digest to HR
    edit_digest_time_uae: Optional[str] = None


# ───────────────────────── endpoints ─────────────────────────
@router.get("/me")
async def me(employee_id: str = Query(...)):
    r = await role_of(employee_id)
    s = r.pop("settings")
    stores = await _all_stores(s)
    r["stores"] = stores if r["view_all"] else sorted(set(r["maker_stores"]) | set(r["approver_stores"]))
    r["shifts"] = await _shifts()
    r["off_blocked_days"] = s.get("off_blocked_days")
    r["pending"] = await _pending_count(r)
    return r


async def _pending_count(r: dict) -> dict:
    waiting = {"$or": [{"status": "pending_director"}, {"status": "published", "revision.status": "pending_director"}]}  # pt.444
    q_r: dict = dict(waiting)
    q_c: dict = {"status": {"$in": ["pending_director", "pending_hr"]}}
    if not (r["is_owner"] or r["is_hr"]):
        q_r = {**waiting, "branch": {"$in": r["approver_stores"]}}
        q_c = {"status": {"$in": ["pending_director", "pending_hr"]}, "branch": {"$in": r["approver_stores"]}}
    return {"rosters": await db[ROSTERS].count_documents(q_r) if (r["is_owner"] or r["is_hr"] or r["approver_stores"]) else 0,
            "changes": await db[CHANGES].count_documents(q_c) if (r["is_owner"] or r["is_hr"] or r["approver_stores"]) else 0,
            "swaps": await db[SWAPS].count_documents({"status": "pending_manager", **({} if r["is_owner"] else {"branch": {"$in": sorted(set(r["maker_stores"]) | set(r["approver_stores"]))}})}) if (r["is_owner"] or r["maker_stores"] or r["approver_stores"]) else 0}


@router.get("/settings")
async def read_settings(employee_id: str = Query(...)):
    r = await role_of(employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner can see Duty Roster settings")
    s = r["settings"]
    ids = set(s.get("hr_approvers") or [])
    for v in (s.get("store_roles") or {}).values():
        ids |= set(v.get("makers") or []) | set(v.get("approvers") or [])
    names = {u["employee_id"]: u.get("name") for u in await db.users.find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1}).to_list(500)}
    cands = await db.users.find({"is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1}).to_list(1000)
    return {**s, "names": names, "candidates": [{**c, "branch": normalize_branch(c.get("branch_id") or "")} for c in cands]}


# ───────────────────────── pt.420 — fixed weekly offs ─────────────────────────
class WeeklyOffIn(BaseModel):
    employee_id: str
    staff_id: str
    dow: Optional[str] = None
    reason: Optional[str] = None


def _wo_access(r: dict, branch: str) -> dict:
    hr = r["is_owner"] or r["is_hr"]
    return {"set": hr or _can_plan(r, branch) or _can_approve(r, branch), "change": hr, "view": hr or _can_plan(r, branch) or _can_approve(r, branch)}


@router.get("/weekly-off")
async def list_weekly_off(employee_id: str = Query(...), branch: str = Query(...)):
    r = await role_of(employee_id)
    b = normalize_branch(branch)
    acc = _wo_access(r, b)
    if not acc["view"]:
        raise HTTPException(403, "Only the store manager, Store Director, HR or the owner can see weekly offs")
    staff = await _staff(b)
    wo = await _weekly_offs([s["employee_id"] for s in staff])
    for s in staff:
        w = wo.get(s["employee_id"]) or {}
        s["weekly_off_set_at"], s["weekly_off_history"] = w.get("updated_at") or w.get("set_at"), (w.get("history") or [])[-5:]
    blocked = set(r["settings"].get("off_blocked_days") or [])
    return {"branch": b, "staff": staff, "allowed_days": [d for d in DOW if d not in blocked], "can": acc, "unset": sum(1 for s in staff if not s.get("weekly_off")),
            "min_headcount": int((r["settings"].get("min_headcount") or {}).get(b) or 0), "thin_share": THIN_SHARE}


@router.post("/weekly-off")
async def set_weekly_off(body: WeeklyOffIn):
    r = await role_of(body.employee_id)
    u = await _user(body.staff_id)
    if not u:
        raise HTTPException(404, "Unknown employee")
    b = normalize_branch(u.get("branch_id") or "")
    acc = _wo_access(r, b)
    dow = (body.dow or "").strip().lower()[:3] or None
    if dow and dow not in DOW:
        raise HTTPException(400, "dow must be mon…sun")
    if dow and dow in set(r["settings"].get("off_blocked_days") or []):
        raise HTTPException(422, f"Weekly off cannot be on a {dow.title()} — blocked by the owner")
    cur = await db[WEEKLY_OFF].find_one({"employee_id": body.staff_id}, {"_id": 0})
    if cur and cur.get("dow"):
        if not acc["change"]:
            raise HTTPException(403, f"{u.get('name')}'s weekly off is already set to {cur['dow'].title()} by {cur.get('set_by_name') or 'the store'} — only HR can change it")
        if cur["dow"] == dow:
            return {"weekly_off": cur, "drafts_updated": 0}
        if not (body.reason or "").strip():
            raise HTTPException(400, "A short reason is required to change a weekly off")
    elif not acc["set"]:
        raise HTTPException(403, "Only the store manager, Store Director or HR can set weekly offs")
    elif not dow:
        raise HTTPException(400, "Pick a day")
    now = _now()
    hist = {"dow": dow, "by": body.employee_id, "name": r["name"], "at": now, "reason": (body.reason or "").strip() or None, "previous": (cur or {}).get("dow")}
    doc = {"employee_id": body.staff_id, "branch": b, "dow": dow, "updated_at": now, "set_by": body.employee_id, "set_by_name": r["name"]}
    if not cur:
        doc["set_at"] = now
    await db[WEEKLY_OFF].update_one({"employee_id": body.staff_id}, {"$set": doc, "$push": {"history": hist}}, upsert=True)
    # bring current drafts in line — only this employee's row, only drafts in the same (test / real) scope; published rosters are never touched
    updated = 0
    today = _uae_today().isoformat()
    test_ids = {x["employee_id"] for x in await db.users.find({"is_test_account": True}, {"_id": 0, "employee_id": 1}).to_list(50)}
    staff_is_test = body.staff_id in test_ids
    async for ros in db[ROSTERS].find({"branch": b, "status": {"$in": ["draft", "rejected"]}, "date_to": {"$gte": today}}, {"_id": 0, "roster_id": 1, "days": 1, "entries": 1, "created_by": 1}):
        if (ros.get("created_by") in test_ids) != staff_is_test:
            continue
        entries = {body.staff_id: dict((ros.get("entries") or {}).get(body.staff_id) or {})}
        before = dict(entries[body.staff_id])
        if dow:
            _apply_weekly_off(entries, {body.staff_id: {"dow": dow}}, ros["days"])
        else:
            entries[body.staff_id] = {d: c for d, c in before.items() if c != OFF}
        if entries[body.staff_id] != before:
            await db[ROSTERS].update_one({"roster_id": ros["roster_id"]}, {"$set": {f"entries.{body.staff_id}": entries[body.staff_id], "updated_at": now}})
            updated += 1
    return {"weekly_off": {**doc, "history": ((cur or {}).get("history") or []) + [hist]}, "drafts_updated": updated}


# ───────────────────────── pt.422 — comp-off ledger (owed vs given) ─────────────────────────
COMP_OFF = "duty_roster_comp_off"  # HR closes an owed off by hand: {employee_id, branch, owed_date, closed_by, closed_by_name, reason, at}
OWED_OVERDUE_WEEKS, OWED_ESCALATE_WEEKS = 2, 4  # pt.423 — Monday nudge to the manager after 2 published weeks, Store Director copied after 4


def _is_wo_day(d: str, wo: Optional[str]) -> bool:
    return bool(wo) and DOW[_d(d).weekday()] == wo


async def _comp_ledger(b: str, staff: List[dict], upto: Optional[date] = None) -> Dict[str, dict]:
    """Per employee: every weekly off worked without another off that week is OWED; an extra OFF in any later published
    week settles the oldest open one; HR may close one by hand (reason kept). Published rosters only."""
    ids = [s["employee_id"] for s in staff]
    q: dict = {"branch": b, "status": "published", **(await _scope_q())}
    if upto:
        q["date_from"] = {"$lte": upto.isoformat()}
    rosters = await db[ROSTERS].find(q, {"_id": 0, "roster_id": 1, "days": 1, "entries": 1, "date_from": 1}).sort("date_from", 1).to_list(200)
    closes: Dict[tuple, dict] = {}
    async for c in db[COMP_OFF].find({"employee_id": {"$in": ids}}, {"_id": 0}):
        closes[(c["employee_id"], c["owed_date"])] = c
    out: Dict[str, dict] = {}
    for s in staff:
        eid, wo = s["employee_id"], s.get("weekly_off")
        items: List[dict] = []
        for ros in rosters:
            ent = (ros.get("entries") or {}).get(eid) or {}
            if not wo or not any(ent.values()):
                continue
            days = ros["days"]
            worked = [d for d in days if _is_wo_day(d, wo) and ent.get(d) and ent.get(d) not in (OFF, LEAVE)]
            spare = [d for d in days if not _is_wo_day(d, wo) and ent.get(d) in (OFF, LEAVE)]  # another off / leave that same week
            for d in worked:
                if spare:
                    items.append({"owed_date": d, "status": "given", "given_date": spare.pop(0), "same_week": True, "roster_id": ros["roster_id"], "week_from": ros["date_from"]})
                elif (eid, d) in closes:
                    c = closes[(eid, d)]
                    items.append({"owed_date": d, "status": "closed", "roster_id": ros["roster_id"], "week_from": ros["date_from"], "closed": {"by": c.get("closed_by"), "name": c.get("closed_by_name"), "reason": c.get("reason"), "at": c.get("at")}})
                else:
                    items.append({"owed_date": d, "status": "open", "roster_id": ros["roster_id"], "week_from": ros["date_from"]})
            extra = [d for d in spare if ent.get(d) == OFF]  # only a real extra OFF settles an older debt
            for it in items:  # oldest first
                if not extra:
                    break
                if it["status"] == "open" and it["owed_date"] < ros["date_from"]:
                    it.update({"status": "given", "given_date": extra.pop(0), "same_week": False, "given_roster_id": ros["roster_id"]})
        for it in items:  # pt.423 — published weeks since the owed week → overdue after 2, escalate after 4
            if it["status"] == "open":
                it["weeks_since"] = sum(1 for ros in rosters if ros["date_from"] > it["week_from"])
                it["overdue"] = it["weeks_since"] >= OWED_OVERDUE_WEEKS
                it["escalate"] = it["weeks_since"] >= OWED_ESCALATE_WEEKS
        out[eid] = {"items": items, "open": sum(1 for x in items if x["status"] == "open"), "given": sum(1 for x in items if x["status"] == "given"),
                    "closed": sum(1 for x in items if x["status"] == "closed"), "open_dates": [x["owed_date"] for x in items if x["status"] == "open"],
                    "overdue": sum(1 for x in items if x.get("overdue"))}
    return out



@router.get("/my-owed")
async def my_owed(employee_id: str = Query(...)):
    """pt.423 — the signed-in employee's own replacement-off ledger (owed / given / closed by HR with the reason)."""
    r = await role_of(employee_id)
    b = normalize_branch(r["branch"] or "")
    me = next((s for s in await _staff(b) if s["employee_id"] == employee_id), None)
    if not me:
        return {"branch": b, "weekly_off": None, "open": 0, "given": 0, "closed": 0, "overdue": 0, "items": []}
    led = (await _comp_ledger(b, [me])).get(employee_id) or {"items": [], "open": 0, "given": 0, "closed": 0, "overdue": 0}
    items = sorted(led["items"], key=lambda x: x["owed_date"])
    open_items = [x for x in items if x["status"] == "open"]
    rest = [x for x in items if x["status"] != "open"][-10:]  # every open one + the latest settled / closed
    return {"branch": b, "weekly_off": me.get("weekly_off"), "open": led["open"], "given": led["given"], "closed": led["closed"], "overdue": led.get("overdue", 0), "items": sorted(open_items + rest, key=lambda x: x["owed_date"])}


async def owed_off_nudge(force: bool = False, dry_run: bool = False, today: Optional[date] = None) -> dict:
    """pt.423 — Monday 11:00 UAE: one WhatsApp + in-app note per store to its managers listing replacement offs still open after
    2 published weeks (with the one-tap 'Give X the off' links); the Store Director is copied for anything open 4+ weeks."""
    today = today or _uae_today()
    key = f"owed_nudge:{today.isoformat()}"
    if not force and await db[REMINDER_LOG].find_one({"key": key}):
        return {"skipped": "already sent", "date": today.isoformat()}
    log_key = key if not force else f"owed_nudge_manual:{_now()[:16]}"
    if not dry_run:  # claim the slot first so a crash mid-way never re-sends to stores already notified
        await db[REMINDER_LOG].update_one({"key": log_key}, {"$set": {"key": log_key, "date": today.isoformat(), "at": _now(), "forced": force, "started": True}}, upsert=True)
    s = await get_settings()
    branches = await _all_stores(s)
    sent: Dict[str, List[str]] = {}
    stores: Dict[str, dict] = {}
    for b in branches:
        staff = await _staff(b)
        if not staff:
            continue
        led = await _comp_ledger(b, staff)
        names = {x["employee_id"]: x.get("name") or x["employee_id"] for x in staff}
        overdue = sorted([{"employee_id": eid, "name": names[eid], **it} for eid, l in led.items() for it in l["items"] if it.get("overdue")], key=lambda x: (-x["weeks_since"], x["owed_date"]))
        if not overdue:
            continue
        lines = [f"{x['name']}: worked weekly off {_nice(x['owed_date'])} — owed for {x['weeks_since']} published weeks" for x in overdue]
        links = []
        for eid in dict.fromkeys(x["employee_id"] for x in overdue):
            links.append(f"Give {names[eid].split(' ')[0]} the off → {_owed_link(eid, b)}")
        text = f"Replacement offs overdue at {b} ({len(overdue)}):\n" + "\n".join(lines) + "\n" + "\n".join(links[:8])
        esc = [x for x in overdue if x.get("escalate")]
        stores[b] = {"overdue": len(overdue), "escalate": len(esc), "text": text, "people": sorted({x["employee_id"] for x in overdue})}
        sent[b] = []
        for mk in await _store_makers(b, s):
            if not dry_run:
                await _notify(mk, f"Overdue replacement offs · {b}", text, "duty_owed_nudge")
            sent[b].append(mk)
        if esc:
            esc_text = f"Copied to you: {len(esc)} replacement off(s) at {b} still open after {OWED_ESCALATE_WEEKS}+ published weeks:\n" + "\n".join(f"{x['name']}: worked weekly off {_nice(x['owed_date'])} — {x['weeks_since']} weeks" for x in esc)
            for ap in (s.get("store_roles") or {}).get(b, {}).get("approvers") or []:
                if ap in sent[b]:
                    continue
                if not dry_run:
                    await _notify(ap, f"Overdue replacement offs · {b}", esc_text, "duty_owed_nudge")
                sent[b].append(ap)
            stores[b]["director_text"] = esc_text
    if not dry_run:
        await db[REMINDER_LOG].update_one({"key": log_key}, {"$set": {"sent": sent, "done": _now(), "stores": {b: {k: v for k, v in x.items() if k not in ("text", "director_text")} for b, x in stores.items()}}})
    nxt = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
    return {"date": today.isoformat(), "next_monday": nxt.isoformat(), "stores": stores, "sent": sent, "dry_run": dry_run}


class NudgeIn(BaseModel):
    employee_id: str
    dry_run: bool = False


@router.post("/weekly-off/owed-nudge")
async def owed_nudge_now(body: NudgeIn):
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner can send the overdue nudge")
    return await owed_off_nudge(force=True, dry_run=body.dry_run)


class CompOffCloseIn(BaseModel):
    employee_id: str
    staff_id: str
    owed_date: str
    reason: Optional[str] = None


@router.post("/weekly-off/comp-off/close")
async def comp_off_close(body: CompOffCloseIn):
    """HR / owner: close an owed replacement off by hand (paid out, waived…) — reason required."""
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner can close an owed off")
    if not (body.reason or "").strip():
        raise HTTPException(400, "A short reason is required")
    u = await _user(body.staff_id)
    if not u:
        raise HTTPException(404, "Unknown employee")
    b = normalize_branch(u.get("branch_id") or "")
    staff = [s for s in await _staff(b) if s["employee_id"] == body.staff_id]
    led = (await _comp_ledger(b, staff)).get(body.staff_id) or {"items": []}
    if body.owed_date not in [x["owed_date"] for x in led["items"] if x["status"] == "open"]:
        raise HTTPException(400, f"Nothing open for {u.get('name')} on {body.owed_date}")
    doc = {"employee_id": body.staff_id, "branch": b, "owed_date": body.owed_date, "closed_by": body.employee_id, "closed_by_name": r["name"], "reason": body.reason.strip(), "at": _now()}
    await db[COMP_OFF].update_one({"employee_id": body.staff_id, "owed_date": body.owed_date}, {"$set": doc}, upsert=True)
    return {"closed": doc, "ledger": (await _comp_ledger(b, staff)).get(body.staff_id)}


class CompOffReopenIn(BaseModel):
    employee_id: str
    staff_id: str
    owed_date: str


@router.post("/weekly-off/comp-off/reopen")
async def comp_off_reopen(body: CompOffReopenIn):
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner can reopen an owed off")
    res = await db[COMP_OFF].delete_one({"employee_id": body.staff_id, "owed_date": body.owed_date})
    if not res.deleted_count:
        raise HTTPException(404, "No closed entry on that date")
    u = await _user(body.staff_id)
    b = normalize_branch((u or {}).get("branch_id") or "")
    staff = [s for s in await _staff(b) if s["employee_id"] == body.staff_id]
    return {"reopened": body.owed_date, "ledger": (await _comp_ledger(b, staff)).get(body.staff_id)}


async def _wo_report(b: str, m: str) -> dict:
    first = datetime.strptime(m + "-01", "%Y-%m-%d").date()
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    staff = await _staff(b)
    rosters = await db[ROSTERS].find({"branch": b, "status": "published", "date_from": {"$lte": last.isoformat()}, "date_to": {"$gte": first.isoformat()}, **(await _scope_q())}, {"_id": 0, "roster_id": 1, "days": 1, "entries": 1, "date_from": 1}).sort("date_from", 1).to_list(20)
    ledger = await _comp_ledger(b, staff)  # every published week — the balance carries across months
    rows = []
    for s in staff:
        eid, wo = s["employee_id"], s.get("weekly_off")
        led = ledger.get(eid) or {"items": [], "open": 0, "given": 0, "closed": 0, "open_dates": []}
        row = {"employee_id": eid, "name": s.get("name"), "designation": s.get("designation"), "weekly_off": wo, "weeks": 0, "worked_on_weekly_off": 0, "comp_off_given": 0, "missed": 0, "no_off_weeks": 0, "dates": [],
               "owed_open": led["open"], "owed_open_dates": led["open_dates"], "given_later": sum(1 for x in led["items"] if x["status"] == "given" and not x.get("same_week")),
               "closed_by_hr": led["closed"], "ledger": [x for x in led["items"] if x["status"] == "open" or x["owed_date"][:7] == m or (x.get("given_date") or "")[:7] == m or ((x.get("closed") or {}).get("at") or "")[:7] == m]}
        for ros in rosters:
            ent = (ros.get("entries") or {}).get(eid) or {}
            days = [d for d in ros["days"] if first.isoformat() <= d <= last.isoformat()]
            if not any(ent.get(d) for d in ros["days"]):
                continue
            row["weeks"] += 1
            offs = [d for d in ros["days"] if ent.get(d) in (OFF, LEAVE)]
            if not offs:
                row["no_off_weeks"] += 1
            if wo:
                for d in days:
                    if DOW[_d(d).weekday()] == wo and ent.get(d) and ent.get(d) not in (OFF, LEAVE):
                        row["worked_on_weekly_off"] += 1
                        row["dates"].append(d)
                        if any(x != d for x in offs):
                            row["comp_off_given"] += 1
                        else:
                            row["missed"] += 1
        rows.append(row)
    rows.sort(key=lambda x: (-x["owed_open"], -x["missed"], -x["worked_on_weekly_off"], x["name"] or ""))
    return {"branch": b, "month": m, "rosters": len(rosters), "rows": rows,
            "totals": {"worked_on_weekly_off": sum(x["worked_on_weekly_off"] for x in rows), "missed": sum(x["missed"] for x in rows), "unset": sum(1 for x in rows if not x["weekly_off"]),
                       "owed_open": sum(x["owed_open"] for x in rows), "given_later": sum(x["given_later"] for x in rows), "closed_by_hr": sum(x["closed_by_hr"] for x in rows)}}


@router.get("/weekly-off/report")
async def weekly_off_report(employee_id: str = Query(...), branch: str = Query(...), month: Optional[str] = Query(None)):
    """HR view: per employee, how often the fixed weekly off was worked on published rosters this month (and whether another off was given)."""
    r = await role_of(employee_id)
    b = normalize_branch(branch)
    if not _wo_access(r, b)["view"]:
        raise HTTPException(403, "Only the store manager, Store Director, HR or the owner can see this report")
    m = month or _uae_today().strftime("%Y-%m")
    try:
        datetime.strptime(m + "-01", "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, "month must be YYYY-MM")
    return await _wo_report(b, m)


# ───────────────────────── pt.421 — monthly HR weekly-off digest ─────────────────────────
def _prev_month(today: date) -> str:
    return (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")


def _app_base() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


def _owed_link(staff_id: str, branch: str) -> str:
    return f"{_app_base()}/duty-roster/owed?staff={staff_id}&branch={quote(branch)}"


def _digest_section(rep: dict, links: bool = False) -> str:
    mon = datetime.strptime(rep["month"] + "-01", "%Y-%m-%d").strftime("%b %Y")
    missed = [x for x in rep["rows"] if x["missed"]]
    comp = [x for x in rep["rows"] if x["worked_on_weekly_off"] and not x["missed"]]
    owed = [x for x in rep["rows"] if x["owed_open"]]
    if not rep["rosters"]:
        line = f"{rep['branch']}: no published roster in {mon}"
    elif not missed and not comp:
        line = f"{rep['branch']}: no missed weekly offs in {mon}"
    else:
        line = f"{rep['branch']}: {len(missed)} missed — " + ", ".join(f"{x['name']} ({x['missed']}: {', '.join(_nice(d) for d in x['dates'][:3])})" for x in missed) if missed else f"{rep['branch']}: none missed"
        if comp:
            line += f" · {len(comp)} worked their weekly off but got another off that week"
    if rep["totals"]["unset"]:
        line += f" · {rep['totals']['unset']} staff without a fixed weekly off"
    if owed:  # pt.422 — running balance (carries across months) + one-tap links for the manager
        line += "\nStill owed a replacement off: " + ", ".join(f"{x['name'] or x['employee_id']} ({x['owed_open']})" for x in owed)
        if links:
            line += "\n" + "\n".join(f"Give {(x['name'] or x['employee_id']).split(' ')[0]} the off → {_owed_link(x['employee_id'], rep['branch'])}" for x in owed[:6])
    return line


async def weekly_off_digest(month: Optional[str] = None, force: bool = False, dry_run: bool = False) -> dict:
    """1st of the month 09:00 UAE: HR approvers + owner get every store's missed weekly offs; each store manager gets their own store."""
    m = month or _prev_month(_uae_today())
    key = f"wo_digest:{m}"
    if not force and await db[REMINDER_LOG].find_one({"key": key}):
        return {"skipped": "already sent", "month": m}
    s = await get_settings()
    first = datetime.strptime(m + "-01", "%Y-%m-%d").date()
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    stores = sorted({normalize_branch(b) for b in await db[ROSTERS].distinct("branch", {"status": "published", "date_from": {"$lte": last.isoformat()}, "date_to": {"$gte": first.isoformat()}})} | set((s.get("store_roles") or {}).keys()))
    sections, manager_sections = {}, {}
    for b in stores:
        rep = await _wo_report(b, m)
        sections[b], manager_sections[b] = _digest_section(rep), _digest_section(rep, links=True)
    mon = first.strftime("%b %Y")
    title = f"Weekly-off digest · {mon}"
    full = "\n".join(sections[b] for b in stores) or f"No stores with a published roster in {mon}."
    sent: Dict[str, str] = {}
    hr = sorted(set(s.get("hr_approvers") or []) | (OWNER_IDS - {"superadmin"}))
    for eid in hr:
        if not dry_run:
            await _notify(eid, title, full + "\nDetails: Portal / app → Duty Roster → Weekly offs → Report.", "duty_weekly_off_digest")
        sent[eid] = "all"
    for b in stores:
        for mk in await _store_makers(b, s):
            if mk in sent:
                continue
            if not dry_run:
                await _notify(mk, title, manager_sections[b] + "\nDetails: app → Duty Roster → Weekly offs → Report.", "duty_weekly_off_digest")
            sent[mk] = b
    if not dry_run:  # manual sends keep their own key so the scheduled 1st-of-month digest is never skipped because of them
        log_key = key if not force else f"wo_digest_manual:{m}:{_now()[:16]}"
        await db[REMINDER_LOG].update_one({"key": log_key}, {"$set": {"key": log_key, "month": m, "at": _now(), "forced": force, "sent": sent, "text": full}}, upsert=True)
    return {"month": m, "stores": stores, "sections": sections, "manager_sections": manager_sections, "sent": sent, "text": full, "dry_run": dry_run}


class DigestIn(BaseModel):
    employee_id: str
    month: Optional[str] = None
    dry_run: bool = False


@router.post("/weekly-off/digest")
async def weekly_off_digest_now(body: DigestIn):
    """HR / owner: send last month's (or `month`) digest now; `dry_run` only returns the text and recipients."""
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner")
    if body.month:
        try:
            datetime.strptime(body.month + "-01", "%Y-%m-%d")
        except ValueError:
            raise HTTPException(400, "month must be YYYY-MM")
    return await weekly_off_digest(body.month, force=True, dry_run=body.dry_run)


# ───────────────────────── pt.421 — my monthly shift share (fairness card) ─────────────────────────
@router.get("/my-fairness")
async def my_fairness(employee_id: str = Query(...), month: Optional[str] = Query(None)):
    """The signed-in employee's own shift mix this month on published rosters vs the store average."""
    u = await _user(employee_id)
    if not u:
        raise HTTPException(404, "Unknown employee")
    b = normalize_branch(u.get("branch_id") or "")
    m = month or _uae_today().strftime("%Y-%m")
    try:
        first = datetime.strptime(m + "-01", "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(400, "month must be YYYY-MM")
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    rosters = await db[ROSTERS].find({"branch": b, "status": "published", "date_from": {"$lte": last.isoformat()}, "date_to": {"$gte": first.isoformat()}}, {"_id": 0, "days": 1, "entries": 1}).to_list(20)
    mine: Dict[str, int] = {}
    store: Dict[str, int] = {}
    off = leave = 0
    wo = ((await _weekly_offs([employee_id])).get(employee_id) or {}).get("dow")
    wo_worked = 0
    for ros in rosters:
        for d in ros["days"]:
            if not (first.isoformat() <= d <= last.isoformat()):
                continue
            for eid, row in (ros.get("entries") or {}).items():
                c = row.get(d)
                if not c or c in (OFF, LEAVE):
                    if eid == employee_id and c == OFF:
                        off += 1
                    elif eid == employee_id and c == LEAVE:
                        leave += 1
                    continue
                store[c] = store.get(c, 0) + 1
                if eid == employee_id:
                    mine[c] = mine.get(c, 0) + 1
                    if wo and DOW[_d(d).weekday()] == wo:
                        wo_worked += 1
    my_total, store_total = sum(mine.values()), sum(store.values())
    out = []
    for sh in await _shifts_for(b, set(store)):   # pt.560 — the store's shifts (+ older ones still in these weeks)
        sid = sh["shift_id"]
        my_share = (mine.get(sid, 0) / my_total) if my_total else 0.0
        st_share = (store.get(sid, 0) / store_total) if store_total else 0.0
        out.append({"shift_id": sid, "name": sh.get("name"), "slots": sh.get("slots"), "count": mine.get(sid, 0), "share": round(my_share, 3), "store_share": round(st_share, 3), "diff": round(my_share - st_share, 3)})
    return {"month": m, "branch": b, "duty_days": my_total, "off": off, "leave": leave, "weekly_off": wo, "worked_on_weekly_off": wo_worked, "by_shift": out, "has_data": my_total > 0}


# ───────────────────────── pt.422 — store fairness leaderboard ─────────────────────────
FAIR_HIGH = 0.10  # flagged "high" from 10 points above the store's evening average


def _mins(t: str) -> int:
    h, m = (t or "0:0").split(":")[:2]
    return int(h) * 60 + int(m)


def _shift_kind(sh: dict) -> str:
    slots = sh.get("slots") or []
    if not slots:
        return "morning"
    first, last = min(_mins(s.get("start")) for s in slots), max(_mins(s.get("end")) for s in slots)
    if first >= 13 * 60:
        return "evening"
    if len(slots) == 1 and last - first >= 11 * 60:
        return "full"
    return "morning"


def _fairness_rows(rosters: List[dict], staff: List[dict], kinds: Dict[str, str], window: Optional[tuple] = None):
    rows = []
    tot = {"evening": 0, "morning": 0, "full": 0, "duty": 0}
    for s in staff:
        c = {"evening": 0, "morning": 0, "full": 0}
        by: Dict[str, int] = {}
        off = leave = 0
        for ros in rosters:
            ent = (ros.get("entries") or {}).get(s["employee_id"]) or {}
            for d, code in ent.items():
                if window and not (window[0] <= d <= window[1]):
                    continue
                if code == OFF:
                    off += 1
                elif code == LEAVE:
                    leave += 1
                elif code in kinds:
                    c[kinds[code]] += 1
                    by[code] = by.get(code, 0) + 1
        duty = sum(c.values())
        for k in c:
            tot[k] += c[k]
        tot["duty"] += duty
        rows.append({"employee_id": s["employee_id"], "name": s.get("name"), "designation": s.get("designation"), "duty_days": duty, "off": off, "leave": leave, "by_shift": by,
                     "evening": c["evening"], "morning": c["morning"], "full": c["full"],
                     "evening_share": round(c["evening"] / duty, 3) if duty else 0.0, "morning_share": round(c["morning"] / duty, 3) if duty else 0.0, "full_share": round(c["full"] / duty, 3) if duty else 0.0})
    avg = {k: (round(tot[k] / tot["duty"], 3) if tot["duty"] else 0.0) for k in ("evening", "morning", "full")}
    for x in rows:
        diff = x["evening_share"] - avg["evening"]
        x["evening_diff"] = round(diff, 3)
        x["flag"] = "high" if x["duty_days"] and diff >= FAIR_HIGH - 1e-9 else ("above" if x["duty_days"] and diff > 0.005 else None)
    rows.sort(key=lambda x: (-x["evening_share"], -x["evening"], x["name"] or ""))
    return rows, avg


@router.get("/fairness")
async def fairness_board(employee_id: str = Query(...), branch: str = Query(...), period: str = Query("4w")):
    """Store-wide shift mix: who carries the most evenings. period = 4w (last 4 published weeks + current draft) | month | 8w."""
    r = await role_of(employee_id)
    b = normalize_branch(branch)
    if not _can_view(r, b):
        raise HTTPException(403, "Not your store")
    if period not in ("4w", "month", "8w"):
        raise HTTPException(400, "period must be 4w, month or 8w")
    today = _uae_today()
    window: Optional[tuple] = None
    sq = await _scope_q()
    if period == "month":
        first = today.replace(day=1)
        last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        window = (first.isoformat(), last.isoformat())
        rosters = await db[ROSTERS].find({"branch": b, "status": "published", "date_from": {"$lte": window[1]}, "date_to": {"$gte": window[0]}, **sq}, {"_id": 0, "roster_id": 1, "days": 1, "entries": 1, "status": 1, "date_from": 1}).sort("date_from", 1).to_list(10)
    else:
        n = 4 if period == "4w" else 8
        rosters = await db[ROSTERS].find({"branch": b, "status": "published", **sq}, {"_id": 0, "roster_id": 1, "days": 1, "entries": 1, "status": 1, "date_from": 1}).sort("date_from", -1).to_list(n)
        rosters.reverse()
        if period == "4w":
            draft = await db[ROSTERS].find_one({"branch": b, "status": {"$in": ["draft", "rejected", "pending_director"]}, "date_to": {"$gte": today.isoformat()}, **sq}, {"_id": 0, "roster_id": 1, "days": 1, "entries": 1, "status": 1, "date_from": 1}, sort=[("date_from", 1)])
            if draft:
                rosters.append(draft)
    shifts = await _shifts()
    kinds = {s["shift_id"]: _shift_kind(s) for s in shifts}
    rows, avg = _fairness_rows(rosters, await _staff(b), kinds, window)
    used = set().union(*[_used_codes(x.get("entries")) for x in rosters]) if rosters else set()
    return {"branch": b, "period": period, "rosters": [{"roster_id": x["roster_id"], "status": x["status"], "date_from": x["date_from"]} for x in rosters],
            "includes_draft": any(x["status"] != "published" for x in rosters), "shifts": [{"shift_id": s["shift_id"], "name": s.get("name"), "kind": kinds[s["shift_id"]]} for s in await _shifts_for(b, used)],
            "avg": avg, "rows": rows, "flagged": sum(1 for x in rows if x["flag"] == "high"), "above": sum(1 for x in rows if x["flag"] == "above"), "high_from": FAIR_HIGH}


# ───────────────────────── pt.420 — suggest a plan ─────────────────────────
FAIR_WEEKS = 4


def _suggest_offs(entries: Dict[str, Dict[str, str]], staff: List[dict], days: List[str], settings: dict) -> List[dict]:
    """pt.527 — owner's rule: every retail staff gets 1 weekly off per 7 days, never on a blocked day (Sat / Sun by default, pt.634).
    Their fixed weekly-off day first, else the allowed blank day with the fewest people off. Existing offs / leave are kept."""
    blocked = set(settings.get("off_blocked_days") if settings.get("off_blocked_days") is not None else DEFAULT_BLOCKED)
    cells: List[dict] = []
    for w in range(0, len(days) - 6, 7):
        week = days[w:w + 7]
        off_count = {d: sum(1 for row in entries.values() if row.get(d) == OFF) for d in week}
        for s in staff:
            row = entries.setdefault(s["employee_id"], {})
            if any(row.get(d) == OFF for d in week) or all(row.get(d) == LEAVE for d in week):
                continue
            free = [d for d in week if not row.get(d) and DOW[_d(d).weekday()] not in blocked]
            if not free:
                continue
            fixed = [d for d in free if DOW[_d(d).weekday()] == s.get("weekly_off")]
            pick = fixed[0] if fixed else min(free, key=lambda d: (off_count[d], week.index(d)))
            row[pick] = OFF
            off_count[pick] += 1
            cells.append({"employee_id": s["employee_id"], "date": pick, "code": OFF})
    return cells


@router.post("/rosters/{roster_id}/suggest")
async def suggest_plan(roster_id: str, body: ActIn):
    """Fill the blank cells of a draft: thin days first, each blank gets the shift the employee is most 'under' (this roster + last 4 published weeks). Nothing is saved — the planner reviews, then saves."""
    r = await role_of(body.employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_plan(r, doc["branch"]):
        raise HTTPException(403, "Only the store manager can plan this roster")
    if doc["status"] not in ("draft", "rejected"):
        raise HTTPException(400, "Only a draft can be auto-filled")
    staff = await _staff(doc["branch"])
    ids = [s["employee_id"] for s in staff]
    all_shifts = await _shifts_for(doc["branch"])   # pt.560 — only the store's own shifts are planned
    shifts = [s["shift_id"] for s in all_shifts]
    if not shifts:
        raise HTTPException(400, "No shift types configured")
    entries: Dict[str, Dict[str, str]] = {eid: dict((doc.get("entries") or {}).get(eid) or {}) for eid in ids}
    await _force_leave(entries, ids, doc["days"])
    offs = _suggest_offs(entries, staff, doc["days"], r["settings"]) if r["settings"].get("suggest_weekly_off", True) else []
    history = await db[ROSTERS].find({"branch": doc["branch"], "status": "published", "date_from": {"$lt": doc["date_from"]}, **(await _scope_q())}, {"_id": 0, "entries": 1}).sort("date_from", -1).to_list(FAIR_WEEKS)
    # pt.423 — fairness auto-fix: whoever the fairness board flags red (10+ pts above the store's evening average over these weeks + this draft)
    # is placed last and only gets an evening shift when the day's evening need is still open after everyone else is placed
    kinds = {s["shift_id"]: _shift_kind(s) for s in all_shifts}
    evening = {sh for sh, k in kinds.items() if k == "evening"}
    fair_rows, _avg = _fairness_rows(list(reversed(history)) + [{"entries": entries}], staff, kinds)
    red = {x["employee_id"]: x for x in fair_rows if x["flag"] == "high"}
    steered: Dict[str, dict] = {}
    tally: Dict[str, Dict[str, int]] = {eid: {sh: 0 for sh in shifts} for eid in ids}
    for src in history + [{"entries": entries}]:
        for eid, row in (src.get("entries") or {}).items():
            for c in row.values():
                if eid in tally and c in tally[eid]:
                    tally[eid][c] += 1
    # target mix of shift types = what the store usually runs (history), else even
    mix = {sh: 0 for sh in shifts}
    for src in history:
        for row in (src.get("entries") or {}).values():
            for c in row.values():
                if c in mix:
                    mix[c] += 1
    if not sum(mix.values()):
        mix = {sh: 1 for sh in shifts}
    tot_mix = sum(mix.values())
    cov = coverage(doc["days"], entries, ids, int((r["settings"].get("min_headcount") or {}).get(doc["branch"]) or 0))
    cells = []
    for d in sorted(doc["days"], key=lambda x: cov["days"][x]["on_duty"]):  # thinnest day first
        blanks = [eid for eid in ids if not entries[eid].get(d)]
        if not blanks:
            continue
        have = dict(cov["days"][d]["by_shift"])
        total_after = sum(have.values()) + len(blanks)
        quota = {sh: max(0, round(total_after * mix[sh] / tot_mix) - have.get(sh, 0)) for sh in shifts}
        placed: Dict[str, int] = {}
        n_red = sum(1 for e in blanks if e in red)  # they will take non-evening shifts → others must cover the evenings
        for eid in sorted(blanks, key=lambda e: (1 if e in red else 0, ids.index(e))):  # red-flagged people go last
            worked = sum(tally[eid].values()) or 1
            pool = shifts
            reserve = {sh: (n_red if sh not in evening else 0) for sh in shifts}
            if eid in red and evening and len(evening) < len(shifts):
                nobody_else = all(e in red or entries[e].get(d) for e in ids)  # everyone else already placed this day
                still_short = any(have.get(sh, 0) + placed.get(sh, 0) < int(total_after * mix[sh] / tot_mix) for sh in evening)  # a real gap, not a rounding remainder
                if not (nobody_else and still_short):
                    pool = [sh for sh in shifts if sh not in evening]
                    steered.setdefault(eid, {"employee_id": eid, "name": red[eid]["name"], "evening_diff": red[eid]["evening_diff"], "days": []})["days"].append(d)
                reserve = {sh: 0 for sh in shifts}
            # shift where this person is most under their fair share, preferring shifts the day still needs
            best = min(pool, key=lambda sh: (0 if quota.get(sh, 0) - reserve[sh] > 0 else 1, tally[eid][sh] / worked - mix[sh] / tot_mix, shifts.index(sh)))
            entries[eid][d] = best
            tally[eid][best] += 1
            quota[best] = quota.get(best, 0) - 1
            placed[best] = placed.get(best, 0) + 1
            cells.append({"employee_id": eid, "date": d, "code": best})
    cells = offs + cells
    v = await validate(doc["branch"], doc["days"], entries, r["settings"])
    return {"entries": entries, "cells": cells, "filled": len(cells), "offs_suggested": len(offs), "weeks_considered": len(history), "validation": v,
            "red_flagged": [{"employee_id": x["employee_id"], "name": x["name"], "evening_diff": x["evening_diff"]} for x in red.values()], "steered": list(steered.values())}


@router.put("/settings")
async def write_settings(body: SettingsIn):
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner can change Duty Roster settings")
    patch = {k: v for k, v in body.model_dump().items() if k != "employee_id" and v is not None}
    if "store_roles" in patch:
        patch["store_roles"] = {normalize_branch(b): {"makers": [str(x) for x in (v.get("makers") or [])], "approvers": [str(x) for x in (v.get("approvers") or [])]} for b, v in patch["store_roles"].items() if b}
    if "off_blocked_days" in patch:
        patch["off_blocked_days"] = [d for d in patch["off_blocked_days"] if d in DOW]
    if "min_headcount" in patch:
        patch["min_headcount"] = {normalize_branch(b): int(n) for b, n in patch["min_headcount"].items() if b and n and int(n) > 0}
    patch["updated_at"], patch["updated_by"] = _now(), body.employee_id
    await db[SETTINGS].update_one({"_id": "settings"}, {"$set": patch}, upsert=True)
    return await db[SETTINGS].find_one({"_id": "settings"}, {"_id": 0})


@router.get("/staff")
async def staff(branch: str = Query(...), employee_id: str = Query(...)):
    r = await role_of(employee_id)
    b = normalize_branch(branch)
    if not _can_view(r, b):
        raise HTTPException(403, "Not your store")
    return {"branch": b, "staff": await _staff(b)}


def _summary(doc: dict) -> dict:
    keys = ("roster_id", "branch", "date_from", "date_to", "days", "status", "version", "created_by", "created_by_name", "created_at", "submitted_at",
            "approved_by", "approved_by_name", "approved_at", "published_at", "rejected_reason", "change_count", "notes", "updated_at", "edit_count")
    out = {k: doc.get(k) for k in keys}
    out["edit_count"] = int(doc.get("edit_count") or 0)
    out["staff_count"] = len(doc.get("entries") or {})
    rev = doc.get("revision") or {}
    out["revision_status"] = rev.get("status") if rev else None  # pt.444 — "pending_director" = edited, waiting for the store head
    out["revision_by"] = (rev.get("submitted_by_name") or rev.get("by_name")) if rev else None
    return out


@router.get("/rosters")
async def list_rosters(employee_id: str = Query(...), branch: Optional[str] = None, status: Optional[str] = None, limit: int = 40):
    r = await role_of(employee_id)
    q: dict = {}
    if branch:
        b = normalize_branch(branch)
        if not _can_view(r, b):
            raise HTTPException(403, "Not your store")
        q["branch"] = b
    elif not r["view_all"]:
        q["branch"] = {"$in": sorted(set(r["maker_stores"]) | set(r["approver_stores"]))}
    if status:
        q["status"] = status
    rows = await db[ROSTERS].find(q, {"_id": 0}).sort("date_from", -1).limit(limit).to_list(limit)
    return {"rosters": [_summary(x) for x in rows]}


@router.get("/rosters/{roster_id}")
async def get_roster(roster_id: str, employee_id: str = Query(...)):
    r = await role_of(employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_view(r, doc["branch"]):
        raise HTTPException(403, "Not your store")
    s = r["settings"]
    doc["validation"] = await validate(doc["branch"], doc["days"], doc.get("entries") or {}, s)
    doc["off_blocked_days"] = list(s.get("off_blocked_days") or [])   # pt.634 — the planner greys out exactly these days
    doc["staff"] = await _staff(doc["branch"])
    doc["shifts"] = await _shifts_for(doc["branch"], _used_codes(doc.get("entries")))   # pt.560 — store-wise shift list
    doc["changes"] = await db[CHANGES].find({"roster_id": roster_id}, {"_id": 0}).sort("requested_at", -1).to_list(50)
    rev = doc.get("revision") or None
    doc["revision"] = rev
    planner, approver = _can_plan(r, doc["branch"]), _can_approve(r, doc["branch"])
    # pt.444 — a published roster is edited by the manager and re-sent to the store head; the live week stays until approved
    doc["entries_live"] = doc.get("entries") or {}
    if rev:
        doc["entries"] = rev.get("entries") or {}
        doc["revision"]["diff"] = _diff_entries(doc["entries_live"], doc["entries"], doc["days"])
    doc["edit_count"] = int(doc.get("edit_count") or 0)
    rev_pending = bool(rev and rev.get("status") == "pending_director")
    today = _uae_today().isoformat()
    # pt.535 — after approval the manager may only change TODAY (approved by the Store Director or HR); HR / owner any day
    edit_days = list(doc["days"]) if doc["status"] != "published" or r["is_owner"] or r["is_hr"] else [d for d in doc["days"] if d == today]
    doc["can"] = {"plan": planner and (doc["status"] in ("draft", "rejected", "published")),
                  "submit": planner and (doc["status"] in ("draft", "rejected") or (doc["status"] == "published" and bool(rev) and not rev_pending)),
                  "approve": approver and (doc["status"] == "pending_director" or rev_pending),
                  "request_change": False,
                  "approve_change_director": approver, "approve_change_hr": r["can_hr_approve"],
                  "delete": (planner and doc["status"] in ("draft", "rejected", "pending_director")) or ((r["is_owner"] or r["is_hr"]) and doc["status"] != "published") or (r["is_owner"] and doc["status"] == "published"),
                  "discard_revision": planner and bool(rev),
                  "edit_days": edit_days if planner else [],
                  "cover": (planner or approver) and doc["status"] == "published" and doc["days"][-1] >= today}
    doc["today"] = today
    doc["reason_types"] = [{"type": k, "label": v} for k, v in REASON_TYPES.items()]
    doc["min_headcount"] = int((s.get("min_headcount") or {}).get(doc["branch"]) or 0)
    doc["thin_share"] = THIN_SHARE
    return doc


def _diff_entries(live: dict, proposed: dict, days: list) -> list:
    out = []
    for eid in sorted(set(live) | set(proposed)):
        for d in days:
            a, b = (live.get(eid) or {}).get(d) or "", (proposed.get(eid) or {}).get(d) or ""
            if a != b:
                out.append({"employee_id": eid, "date": d, "from_code": a, "to_code": b})
    return out


@router.get("/inbox")
async def inbox(employee_id: str = Query(...)):
    """pt.419 — everything waiting for THIS person's decision: rosters (Store Director), change requests (Director / HR), swaps (store manager)."""
    r = await role_of(employee_id)
    if not (r["is_owner"] or r["is_hr"] or r["maker_stores"] or r["approver_stores"]):
        raise HTTPException(403, "Nothing to approve — you have no roster authority")
    shifts = {x["shift_id"]: x for x in await _shifts()}
    rosters: List[dict] = []
    if r["is_owner"] or r["is_hr"] or r["approver_stores"]:
        # pt.444 — new rosters waiting for approval + published weeks the manager edited and re-sent
        waiting = {"$or": [{"status": "pending_director"}, {"status": "published", "revision.status": "pending_director"}]}
        q_r: dict = waiting if (r["is_owner"] or r["is_hr"]) else {**waiting, "branch": {"$in": r["approver_stores"]}}
        rosters = [_summary(x) for x in await db[ROSTERS].find(q_r, {"_id": 0}).sort("date_from", 1).to_list(50)]
    changes: List[dict] = []
    if r["is_owner"] or r["is_hr"] or r["approver_stores"]:
        if r["is_owner"] or r["is_hr"]:
            q_c: dict = {"status": {"$in": ["pending_director", "pending_hr"]}}
        else:
            q_c = {"status": {"$in": ["pending_director", "pending_hr"]}, "branch": {"$in": r["approver_stores"]}}
        for ch in await db[CHANGES].find(q_c, {"_id": 0}).sort("requested_at", 1).to_list(100):
            for it in ch.get("items") or []:
                it["from_label"], it["to_label"] = _code_label(it.get("from_code") or "", shifts), _code_label(it.get("to_code") or "", shifts)
            ch["can"] = {"decide": _can_approve(r, ch["branch"])}
            changes.append(ch)
    swaps: List[dict] = []
    if r["is_owner"] or r["maker_stores"] or r["approver_stores"]:
        q_s: dict = {"status": "pending_manager"}
        if not r["is_owner"]:
            q_s["branch"] = {"$in": sorted(set(r["maker_stores"]) | set(r["approver_stores"]))}
        swaps = [sw for sw in _decorate_swaps(await db[SWAPS].find(q_s, {"_id": 0}).sort("requested_at", 1).to_list(100), r, shifts) if sw["can"]["approve"]]
    from routes import duty_roster_cover as C  # pt.535 — covers to pick + sick notes for HR
    extra = await C.inbox_items(r)
    counts = {"rosters": len(rosters), "changes": len(changes), "swaps": len(swaps), "covers": len(extra["covers"]), "sick_notes": len(extra["sick_notes"])}
    counts["total"] = sum(counts.values())
    return {"rosters": rosters, "changes": changes, "swaps": swaps, **extra, "counts": counts, "shifts": list(shifts.values()),
            "role": {k: r[k] for k in ("is_owner", "is_hr", "maker_stores", "approver_stores", "can_hr_approve")}}


@router.post("/rosters")
async def create_roster(body: RosterIn):
    r = await role_of(body.employee_id)
    b = normalize_branch(body.branch)
    if not _can_plan(r, b):
        raise HTTPException(403, "Only the store manager (roster maker) of this store can plan its duty roster")
    return await _create_roster(r, b, body.date_from, body.days, body.copy_from, body.entries, body.notes or "")


async def _create_roster(r: dict, b: str, date_from: str, n_days: int, copy_from: Optional[str], body_entries: Optional[Dict[str, Dict[str, str]]] = None, notes: str = "") -> dict:
    if not 1 <= n_days <= MAX_DAYS:
        raise HTTPException(400, f"Pick 1–{MAX_DAYS} days")
    try:
        start = _d(date_from)
    except Exception:
        raise HTTPException(400, "date_from must be YYYY-MM-DD")
    days = [(start + timedelta(days=i)).isoformat() for i in range(n_days)]
    clash = await db[ROSTERS].find_one({"branch": b, "status": {"$ne": "rejected"}, "date_from": {"$lte": days[-1]}, "date_to": {"$gte": days[0]}}, {"_id": 0, "roster_id": 1, "date_from": 1, "date_to": 1, "status": 1})
    if clash:
        raise HTTPException(409, f"{b} already has a roster {_nice(clash['date_from'])}–{_nice(clash['date_to'])} ({clash['status']}). Open it instead.")
    entries: Dict[str, Dict[str, str]] = {}
    if copy_from:
        src = await db[ROSTERS].find_one({"roster_id": copy_from, "branch": b}, {"_id": 0, "days": 1, "entries": 1})
        if src and src.get("days"):
            blocked = set(r["settings"].get("off_blocked_days") or [])
            for eid, row in (src.get("entries") or {}).items():
                entries[eid] = {}
                for i, d in enumerate(days):
                    sd = src["days"][i % len(src["days"])]
                    if row.get(sd) and not (row[sd] == OFF and DOW[_d(d).weekday()] in blocked):
                        entries[eid][d] = row[sd]
    for eid, row in (body_entries or {}).items():
        entries[eid] = {d: c for d, c in row.items() if d in days and c}
    staff = await _staff(b)
    staff_ids = {s["employee_id"] for s in staff}
    entries = {eid: row for eid, row in entries.items() if eid in staff_ids}
    if not body_entries:
        _apply_weekly_off(entries, {s["employee_id"]: {"dow": s["weekly_off"]} for s in staff if s.get("weekly_off")}, days)
    await _force_leave(entries, list(staff_ids), days)
    v = await validate(b, days, entries, r["settings"])
    if v.get("errors"):
        raise HTTPException(422, {"detail": "Fix the blocked items before saving", "validation": v})
    doc = {"roster_id": f"DR-{b.replace(' ', '')[:6]}-{days[0].replace('-', '')}-{uuid.uuid4().hex[:4].upper()}", "branch": b, "date_from": days[0], "date_to": days[-1], "days": days,
           "status": "draft", "version": 0, "entries": entries, "notes": notes, "created_by": r["employee_id"], "created_by_name": r["name"],
           "created_at": _now(), "updated_at": _now(), "change_count": 0}
    await db[ROSTERS].insert_one(dict(doc))
    doc["validation"] = v
    return doc


# ───────────────────────── pt.422 — digest link: open the next draft with the owed off pre-filled ─────────────────────────
class OwedOpenIn(BaseModel):
    employee_id: str
    staff_id: str
    branch: Optional[str] = None


@router.post("/owed/open")
async def owed_open(body: OwedOpenIn):
    """Manager taps the digest link: find (or create from the last published pattern) the next draft of the store and place a
    replacement OFF for the staff member on the best-covered day. Returns where to go."""
    r = await role_of(body.employee_id)
    u = await _user(body.staff_id)
    if not u:
        raise HTTPException(404, "Unknown employee")
    b = normalize_branch(body.branch or u.get("branch_id") or "")
    if not _can_plan(r, b):
        raise HTTPException(403, "Only the store manager of this store can place a replacement off")
    staff = await _staff(b)
    me = next((s for s in staff if s["employee_id"] == body.staff_id), None)
    if not me:
        raise HTTPException(400, f"{u.get('name')} is not on {b}'s staff list")
    today = _uae_today().isoformat()
    led = (await _comp_ledger(b, [me])).get(body.staff_id) or {"open": 0, "open_dates": []}
    created = False
    scope_q = await _scope_q()
    draft = await db[ROSTERS].find_one({"branch": b, "status": {"$in": ["draft", "rejected"]}, "date_to": {"$gte": today}, **scope_q}, {"_id": 0}, sort=[("date_from", 1)])
    if not draft:
        latest = await db[ROSTERS].find_one({"branch": b, "status": {"$nin": ["rejected"]}, **scope_q}, {"_id": 0, "date_to": 1, "status": 1, "roster_id": 1}, sort=[("date_to", -1)])
        last_pub = await db[ROSTERS].find_one({"branch": b, "status": "published", **scope_q}, {"_id": 0, "roster_id": 1}, sort=[("date_from", -1)])
        base = max(_d(today), _d(latest["date_to"]) + timedelta(days=1)) if latest else _d(today)
        start = base + timedelta(days=(7 - base.weekday()) % 7)  # next Monday on/after base
        draft = await _create_roster(r, b, start.isoformat(), 7, (last_pub or {}).get("roster_id"))
        draft.pop("validation", None)
        created = True
    entries = draft.get("entries") or {}
    row = dict(entries.get(body.staff_id) or {})
    wo = me.get("weekly_off")
    blocked = set(r["settings"].get("off_blocked_days") or [])
    existing = [d for d in draft["days"] if row.get(d) == OFF and not _is_wo_day(d, wo)]
    base = {"roster_id": draft["roster_id"], "created": created, "staff_name": me.get("name"), "owed_open": led["open"], "owed_dates": led["open_dates"], "branch": b}
    if not led["open"]:  # stale link: settled / closed since the digest went out → just open the draft, place nothing
        return {**base, "date": existing[0] if existing else None, "already": bool(existing), "nothing_owed": True}
    if existing:
        return {**base, "date": existing[0], "already": True, "nothing_owed": False}
    cov = coverage(draft["days"], entries, [s["employee_id"] for s in staff], int((r["settings"].get("min_headcount") or {}).get(b) or 0))
    cands = [d for d in draft["days"] if d >= today and DOW[_d(d).weekday()] not in blocked and not _is_wo_day(d, wo) and row.get(d) not in (OFF, LEAVE)]
    if not cands:
        raise HTTPException(400, f"No free day left for {me.get('name')} in the draft {_nice(draft['date_from'])}–{_nice(draft['date_to'])}")
    best = max(cands, key=lambda d: (cov["days"][d]["on_duty"], -draft["days"].index(d)))
    row[best] = OFF
    mark = {"employee_id": body.staff_id, "date": best, "owed_dates": led["open_dates"][:3], "by": body.employee_id, "at": _now()}
    await db[ROSTERS].update_one({"roster_id": draft["roster_id"]}, {"$set": {f"entries.{body.staff_id}": row, "updated_at": _now(), "updated_by": body.employee_id}, "$push": {"comp_offs": mark}})
    return {**base, "date": best, "already": False, "nothing_owed": False}


@router.put("/rosters/{roster_id}")
async def save_roster(roster_id: str, body: EntriesIn, force: bool = Query(False)):
    r = await role_of(body.employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_plan(r, doc["branch"]):
        raise HTTPException(403, "Only the store manager, HR or the owner can edit this roster")
    if doc["status"] not in ("draft", "rejected", "published"):
        raise HTTPException(400, "This roster is " + doc["status"].replace("_", " ") + " — wait for the store head's decision")
    if doc["status"] == "published" and (doc.get("revision") or {}).get("status") == "pending_director":
        raise HTTPException(400, "Your edit is already with the store head — wait for the decision (or discard it) before editing again")
    staff_ids = {s["employee_id"] for s in await _staff(doc["branch"])}
    entries = {eid: {d: c for d, c in row.items() if d in doc["days"] and c} for eid, row in body.entries.items() if eid in staff_ids}
    await _force_leave(entries, list(staff_ids), doc["days"])
    v = await validate(doc["branch"], doc["days"], entries, r["settings"])
    if v["errors"]:
        raise HTTPException(422, {"detail": "Fix the blocked items before saving", "validation": v})
    if doc["status"] == "published":  # pt.444 — edits to a published week are kept aside until the store head approves them
        diff = _diff_entries(doc.get("entries") or {}, entries, doc["days"])
        today = _uae_today().isoformat()
        other = sorted({it["date"] for it in diff if it["date"] != today})
        if other and not (r["is_owner"] or r["is_hr"]):  # pt.535 — after approval the manager changes only today
            raise HTTPException(400, f"This week is approved — only today's duties ({_nice(today)}) can be changed here. For {', '.join(_nice(d) for d in other[:3])} use Emergency cover, or the staff can swap shifts in My Duty.")
        rev = {"entries": entries, "status": "editing", "by": body.employee_id, "by_name": r["name"], "at": _now(), "note": body.notes or "", "reason_type": _reason_type(body.reason_type) or None}
        await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": {"revision": rev, "updated_at": _now(), "updated_by": body.employee_id}})
        return {"saved": True, "validation": v, "status": "published", "revision": "editing", "changed_cells": len(diff)}
    patch = {"entries": entries, "updated_at": _now(), "updated_by": body.employee_id}
    if body.notes is not None:
        patch["notes"] = body.notes
    if doc["status"] == "rejected":
        patch["status"] = "draft"
    await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": patch})
    return {"saved": True, "validation": v, "status": patch.get("status", doc["status"])}


@router.post("/rosters/{roster_id}/submit")
async def submit_roster(roster_id: str, body: ActIn):
    r = await role_of(body.employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_plan(r, doc["branch"]):
        raise HTTPException(403, "Only the store manager, HR or the owner can submit this roster")
    if doc["status"] == "published":  # pt.444 — re-send an edited week to the store head
        rev = doc.get("revision") or {}
        if not rev:
            raise HTTPException(400, "Nothing was edited — change the cells and save first")
        if rev.get("status") == "pending_director":
            raise HTTPException(400, "Already with the store head")
        diff = _diff_entries(doc.get("entries") or {}, rev.get("entries") or {}, doc["days"])
        if not diff:
            raise HTTPException(400, "Nothing actually changed")
        rt = _reason_type(body.reason_type) or rev.get("reason_type") or ""
        if not rt:
            raise HTTPException(400, "Pick the reason type: Medical, Family emergency, Approved leave, Swap or Store need")
        note = (body.reason or "").strip()[:300] or rev.get("note") or ""
        v = await validate(doc["branch"], doc["days"], rev.get("entries") or {}, r["settings"])
        if v["errors"]:
            raise HTTPException(422, {"detail": "Fix the blocked items before submitting", "validation": v})
        await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": {"revision.status": "pending_director", "revision.submitted_at": _now(), "revision.submitted_by": body.employee_id, "revision.submitted_by_name": r["name"], "revision.changed_cells": len(diff),
                                                                         "revision.reason_type": rt, "revision.note": note}})
        # pt.535 — the Store Director OR HR approves (whoever acts first decides)
        hr = [h for h in (r["settings"].get("hr_approvers") or DEFAULT_HR)]
        approvers = [a for a in dict.fromkeys(await _approver_ids(doc["branch"], r["settings"]) + hr) if a != body.employee_id]
        for a in approvers:
            await _ask("roster", roster_id, a, "Duty roster edited — approve the changes", f"{doc['branch']} {_nice(doc['date_from'])}–{_nice(doc['date_to'])}: {len(diff)} duty change(s) by {r['name']} (edit #{int(doc.get('edit_count') or 0) + 1}) — {REASON_TYPES[rt]}{': ' + note if note else ''}. Staff keep the current duty until the Store Director or HR approves.", sub="rev", ref_type="duty_roster")
        return {"status": "published", "revision": "pending_director", "changed_cells": len(diff), "notified": approvers, "reason_type": rt}
    if doc["status"] not in ("draft", "rejected"):
        raise HTTPException(400, "Already " + doc["status"].replace("_", " "))
    v = await validate(doc["branch"], doc["days"], doc.get("entries") or {}, r["settings"])
    if v["errors"]:
        raise HTTPException(422, {"detail": "Fix the blocked items before submitting", "validation": v})
    if not doc.get("entries"):
        raise HTTPException(400, "Nothing planned yet")
    await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": {"status": "pending_director", "submitted_at": _now(), "submitted_by": body.employee_id, "rejected_reason": None}})
    approvers = [a for a in await _approver_ids(doc["branch"], r["settings"]) if a != body.employee_id]
    for a in approvers:
        await _ask("roster", roster_id, a, "Duty roster awaiting your approval", f"{doc['branch']} {_nice(doc['date_from'])}–{_nice(doc['date_to'])} by {r['name']} ({len(doc.get('entries') or {})} staff).", ref_type="duty_roster")
    return {"status": "pending_director", "notified": approvers}


@router.post("/rosters/{roster_id}/approve")
async def approve_roster(roster_id: str, body: ActIn):
    r = await role_of(body.employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_approve(r, doc["branch"]):
        raise HTTPException(403, "Only the store head (Store Director), HR or the owner can approve")
    rev = doc.get("revision") or {}
    if doc["status"] == "published" and rev.get("status") == "pending_director":  # pt.444 — approve the manager's edit
        live, proposed = doc.get("entries") or {}, rev.get("entries") or {}
        diff = _diff_entries(live, proposed, doc["days"])
        names = {x["employee_id"]: x.get("name") for x in await _staff(doc["branch"])}
        now = _now()
        rt = rev.get("reason_type") or "store_need"
        why = REASON_TYPES.get(rt, "Store need") + (f": {rev['note']}" if rev.get("note") else "")
        for it in diff:
            await db[HISTORY].insert_one({"branch": doc["branch"], "roster_id": roster_id, "change_id": f"EDIT-{int(doc.get('edit_count') or 0) + 1}", "employee_id": it["employee_id"], "name": names.get(it["employee_id"]),
                                          "date": it["date"], "from_code": it["from_code"], "to_code": it["to_code"], "reason": why, "reason_type": rt, "kind": "edit",
                                          "requested_by": rev.get("submitted_by") or rev.get("by"), "requested_by_name": rev.get("submitted_by_name") or rev.get("by_name"), "approved_by": body.employee_id, "approved_by_name": r["name"], "at": now})
        patch = {"entries": proposed, "approved_by": body.employee_id, "approved_by_name": r["name"], "approved_at": now, "updated_at": now, "revision": None,
                 "last_edit": {"by": rev.get("submitted_by"), "by_name": rev.get("submitted_by_name"), "approved_by_name": r["name"], "at": now, "changed_cells": len(diff)}}
        await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": patch, "$inc": {"version": 1, "edit_count": 1, "change_count": len(diff)}})
        doc.update(patch)
        affected = {it["employee_id"] for it in diff}
        sent = await _announce(doc, changed_only=affected, headline="Duty roster changed")
        await _notify(rev.get("submitted_by") or doc["created_by"], "Duty roster edit approved", f"{doc['branch']} {_nice(doc['date_from'])}–{_nice(doc['date_to'])}: {len(diff)} change(s) approved by {r['name']} — staff informed.", "duty_roster", wa=False)
        return {"status": "published", "revision": "approved", "staff_notified": sent, "edit_count": int(doc.get("edit_count") or 0) + 1}
    if doc["status"] != "pending_director":
        raise HTTPException(400, "Roster is " + doc["status"].replace("_", " "))
    patch = {"status": "published", "approved_by": body.employee_id, "approved_by_name": r["name"], "approved_at": _now(), "published_at": _now(), "version": 1}
    await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": patch})
    doc.update(patch)
    sent = await _announce(doc)
    await _notify(doc["created_by"], "Duty roster approved", f"{doc['branch']} {_nice(doc['date_from'])}–{_nice(doc['date_to'])} approved by {r['name']} — staff have been informed.", "duty_roster", wa=False)
    return {"status": "published", "staff_notified": sent}


@router.post("/rosters/{roster_id}/reject")
async def reject_roster(roster_id: str, body: ActIn):
    r = await role_of(body.employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_approve(r, doc["branch"]):
        raise HTTPException(403, "Only the store head (Store Director), HR or the owner can send it back")
    rev = doc.get("revision") or {}
    if doc["status"] == "published" and rev.get("status") == "pending_director":  # pt.444 — send the edit back; the live week stays
        if not (body.reason or "").strip():
            raise HTTPException(400, "Please say what should change")
        await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": {"revision.status": "editing", "revision.rejected_reason": body.reason.strip(), "revision.rejected_by_name": r["name"], "revision.rejected_at": _now()}})
        await _notify(rev.get("submitted_by") or doc["created_by"], "Duty roster edit sent back", f"{doc['branch']} {_nice(doc['date_from'])}–{_nice(doc['date_to'])}: {body.reason.strip()} — {r['name']}. The current week stays as published.", "duty_roster")
        return {"status": "published", "revision": "editing"}
    if doc["status"] != "pending_director":
        raise HTTPException(400, "Roster is " + doc["status"].replace("_", " "))
    if not (body.reason or "").strip():
        raise HTTPException(400, "Please say what should change")
    await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": {"status": "rejected", "rejected_reason": body.reason.strip(), "rejected_by": body.employee_id, "rejected_at": _now()}})
    await _notify(doc["created_by"], "Duty roster sent back", f"{doc['branch']} {_nice(doc['date_from'])}–{_nice(doc['date_to'])}: {body.reason.strip()} — {r['name']}", "duty_roster")
    return {"status": "rejected"}


TRASH = "duty_roster_trash"


@router.delete("/rosters/{roster_id}")
async def delete_roster(roster_id: str, employee_id: str = Query(...), reason: Optional[str] = None):
    """pt.444 — remove a roster. Manager / HR / owner: drafts, sent-back and waiting ones; a published week only the owner (007).
    The document is kept in duty_roster_trash so nothing is lost."""
    r = await role_of(employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if doc["status"] == "published":
        if not r["is_owner"]:
            raise HTTPException(403, "A published roster can only be deleted by the owner (007) — staff already have it")
    elif not (_can_plan(r, doc["branch"]) or r["is_hr"]):
        raise HTTPException(403, "Only the store manager, HR or the owner can delete this roster")
    await db[TRASH].insert_one({"kind": "roster", "doc": doc, "deleted_by": employee_id, "deleted_by_name": r["name"], "deleted_at": _now(), "reason": (reason or "").strip()})
    await db[ROSTERS].delete_one({"roster_id": roster_id})
    await db[CHANGES].delete_many({"roster_id": roster_id, "status": {"$in": ["pending_director", "pending_hr"]}})
    return {"deleted": True, "roster_id": roster_id, "status_was": doc["status"]}


@router.post("/rosters/{roster_id}/revision/discard")
async def discard_revision(roster_id: str, body: ActIn):
    """pt.444 — the manager drops an edit that was not approved yet; the published week stays."""
    r = await role_of(body.employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0, "branch": 1, "revision": 1})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_plan(r, doc["branch"]):
        raise HTTPException(403, "Only the store manager, HR or the owner can discard the edit")
    if not doc.get("revision"):
        raise HTTPException(400, "Nothing to discard")
    await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": {"revision": None, "updated_at": _now()}})
    return {"discarded": True}


@router.delete("/weekly-off/{staff_id}")
async def clear_weekly_off(staff_id: str, employee_id: str = Query(...), reason: Optional[str] = None):
    """pt.444 — HR / owner clear one person's fixed weekly off (a copy is kept in the trash)."""
    r = await role_of(employee_id)
    if not (r["is_owner"] or r["is_hr"]):
        raise HTTPException(403, "Only HR or the owner can clear a weekly off")
    cur = await db[WEEKLY_OFF].find_one({"employee_id": staff_id}, {"_id": 0})
    if not cur:
        return {"cleared": False}
    await db[TRASH].insert_one({"kind": "weekly_off", "doc": cur, "deleted_by": employee_id, "deleted_by_name": r["name"], "deleted_at": _now(), "reason": (reason or "").strip()})
    await db[WEEKLY_OFF].delete_one({"employee_id": staff_id})
    return {"cleared": True, "was": cur.get("dow")}


class ClearWoIn(BaseModel):
    employee_id: str
    branch: Optional[str] = None  # None / "ALL" = every store
    reason: Optional[str] = None


@router.post("/weekly-off/clear")
async def clear_weekly_offs(body: ClearWoIn):
    """pt.444 — HR / owner clear every fixed weekly off of a store (or all stores). Copies go to the trash."""
    r = await role_of(body.employee_id)
    if not (r["is_owner"] or r["is_hr"]):
        raise HTTPException(403, "Only HR or the owner can clear weekly offs")
    q: dict = {}
    if body.branch and body.branch.upper() != "ALL":
        b = normalize_branch(body.branch)
        ids = [s["employee_id"] for s in await _staff(b)]
        q = {"$or": [{"branch": b}, {"employee_id": {"$in": ids}}]}
    rows = await db[WEEKLY_OFF].find(q, {"_id": 0}).to_list(2000)
    if rows:
        await db[TRASH].insert_many([{"kind": "weekly_off", "doc": w, "deleted_by": body.employee_id, "deleted_by_name": r["name"], "deleted_at": _now(), "reason": (body.reason or "").strip()} for w in rows])
        await db[WEEKLY_OFF].delete_many({"employee_id": {"$in": [w["employee_id"] for w in rows]}})
    return {"cleared": len(rows), "branch": body.branch or "ALL"}


@router.post("/rosters/{roster_id}/changes")
async def request_change(roster_id: str, body: ChangeIn):
    r = await role_of(body.employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not (_can_plan(r, doc["branch"]) or _can_approve(r, doc["branch"])):
        raise HTTPException(403, "Only the store manager / director can request a change")
    if doc["status"] != "published":
        raise HTTPException(400, "Only a published roster can be changed this way")
    if not body.items:
        raise HTTPException(400, "No changes")
    s = r["settings"]
    blocked = set(s.get("off_blocked_days") or [])
    items = []
    names = {x["employee_id"]: x.get("name") for x in await _staff(doc["branch"])}
    today = _uae_today().isoformat()
    for it in body.items:
        if it.date not in doc["days"]:
            raise HTTPException(400, f"{it.date} is outside this roster")
        if it.date != today and not (r["is_owner"] or r["is_hr"]):  # pt.535 — approved week: only today, the rest via cover / swaps
            raise HTTPException(400, f"This week is approved — only today's duties ({_nice(today)}) can be changed. Use Emergency cover or a shift swap for {_nice(it.date)}.")
        if not (it.reason or "").strip():
            raise HTTPException(400, f"A reason is required for {names.get(it.employee_id, it.employee_id)} on {_nice(it.date)}")
        if it.to_code == OFF and DOW[_d(it.date).weekday()] in blocked:
            raise HTTPException(422, f"Weekly off on {_nice(it.date)} is not allowed ({_d(it.date).strftime('%A')}s are blocked)")
        frm = (doc.get("entries") or {}).get(it.employee_id, {}).get(it.date) or ""
        if frm == it.to_code:
            continue
        items.append({"employee_id": it.employee_id, "name": names.get(it.employee_id, it.employee_id), "date": it.date, "from_code": frm, "to_code": it.to_code, "reason": it.reason.strip()})
    if not items:
        raise HTTPException(400, "Nothing actually changed")
    ch = {"change_id": f"DRC-{uuid.uuid4().hex[:8].upper()}", "roster_id": roster_id, "branch": doc["branch"], "items": items, "status": "pending_director",
          "requested_by": body.employee_id, "requested_by_name": r["name"], "requested_at": _now(), "trail": [{"step": "requested", "by": body.employee_id, "name": r["name"], "at": _now()}]}
    await db[CHANGES].insert_one(dict(ch))
    approvers = [a for a in await _approver_ids(doc["branch"], s) if a != body.employee_id]
    for a in approvers:
        await _ask("roster_change", ch["change_id"], a, "Duty roster change needs your approval", f"{doc['branch']}: {len(items)} change(s) by {r['name']} — e.g. {items[0]['name']} {_nice(items[0]['date'])}: {items[0]['reason'][:60]}.", ref_type="duty_roster_change")
    return {"change_id": ch["change_id"], "status": ch["status"], "items": len(items)}


async def _apply_change(ch: dict, by: str, by_name: str) -> set:
    doc = await db[ROSTERS].find_one({"roster_id": ch["roster_id"]}, {"_id": 0})
    entries = doc.get("entries") or {}
    affected = set()
    for it in ch["items"]:
        entries.setdefault(it["employee_id"], {})
        if it["to_code"]:
            entries[it["employee_id"]][it["date"]] = it["to_code"]
        else:
            entries[it["employee_id"]].pop(it["date"], None)
        affected.add(it["employee_id"])
        await db[HISTORY].insert_one({"branch": ch["branch"], "roster_id": ch["roster_id"], "change_id": ch["change_id"], "employee_id": it["employee_id"], "name": it.get("name"),
                                      "date": it["date"], "from_code": it["from_code"], "to_code": it["to_code"], "reason": it["reason"],
                                      "requested_by": ch["requested_by"], "requested_by_name": ch.get("requested_by_name"), "approved_by": by, "approved_by_name": by_name, "at": _now()})
    await db[ROSTERS].update_one({"roster_id": ch["roster_id"]}, {"$set": {"entries": entries, "updated_at": _now()}, "$inc": {"version": 1, "change_count": len(ch["items"])}})
    doc["entries"] = entries
    await _announce(doc, changed_only=affected, headline="Duty roster changed")
    return affected


@router.post("/changes/{change_id}/approve")
async def approve_change(change_id: str, body: ActIn):
    r = await role_of(body.employee_id)
    ch = await db[CHANGES].find_one({"change_id": change_id}, {"_id": 0})
    if not ch:
        raise HTTPException(404, "Change not found")
    now = _now()
    if ch["status"] == "pending_director":
        if not _can_approve(r, ch["branch"]):
            raise HTTPException(403, "Only the store head (Store Director), HR or the owner approves")
        # pt.444 — one approval only: the store head's decision applies the change (no HR step any more)
        affected = await _apply_change(ch, body.employee_id, r["name"])
        await db[CHANGES].update_one({"change_id": change_id}, {"$set": {"status": "approved", "director_by": body.employee_id, "director_at": now, "hr_by": body.employee_id, "hr_at": now, "applied_at": now},
                                                                 "$push": {"trail": {"step": "director_approved", "by": body.employee_id, "name": r["name"], "at": now}}})
        await _notify(ch["requested_by"], "Duty roster change approved", f"{ch['branch']}: {len(ch['items'])} change(s) applied — staff informed.", "duty_roster", wa=False)
        return {"status": "approved", "staff_notified": len(affected)}
    if ch["status"] == "pending_hr":
        if not r["can_hr_approve"]:
            raise HTTPException(403, "Only HR / owner gives the final approval")
        affected = await _apply_change(ch, body.employee_id, r["name"])
        await db[CHANGES].update_one({"change_id": change_id}, {"$set": {"status": "approved", "hr_by": body.employee_id, "hr_at": now, "applied_at": now}, "$push": {"trail": {"step": "hr_approved", "by": body.employee_id, "name": r["name"], "at": now}}})
        await _notify(ch["requested_by"], "Duty roster change approved", f"{ch['branch']}: {len(ch['items'])} change(s) applied — staff informed.", "duty_roster", wa=False)
        return {"status": "approved", "staff_notified": len(affected)}
    raise HTTPException(400, "Change is already " + ch["status"])


@router.post("/changes/{change_id}/reject")
async def reject_change(change_id: str, body: ActIn):
    r = await role_of(body.employee_id)
    ch = await db[CHANGES].find_one({"change_id": change_id}, {"_id": 0})
    if not ch:
        raise HTTPException(404, "Change not found")
    if ch["status"] not in ("pending_director", "pending_hr"):
        raise HTTPException(400, "Change is already " + ch["status"])
    if ch["status"] == "pending_director" and not _can_approve(r, ch["branch"]):
        raise HTTPException(403, "Only the Store Director can reject at this step")
    if ch["status"] == "pending_hr" and not r["can_hr_approve"]:
        raise HTTPException(403, "Only HR / owner can reject at this step")
    if not (body.reason or "").strip():
        raise HTTPException(400, "Please give a reason")
    await db[CHANGES].update_one({"change_id": change_id}, {"$set": {"status": "rejected", "rejected_by": body.employee_id, "rejected_at": _now(), "reject_reason": body.reason.strip()}, "$push": {"trail": {"step": "rejected", "by": body.employee_id, "name": r["name"], "at": _now(), "reason": body.reason.strip()}}})
    await _notify(ch["requested_by"], "Duty roster change rejected", f"{ch['branch']}: {body.reason.strip()} — {r['name']}", "duty_roster")
    return {"status": "rejected"}


@router.get("/changes")
async def list_changes(employee_id: str = Query(...), branch: Optional[str] = None, status: Optional[str] = None, limit: int = 50):
    r = await role_of(employee_id)
    q: dict = {}
    if branch:
        b = normalize_branch(branch)
        if not _can_view(r, b):
            raise HTTPException(403, "Not your store")
        q["branch"] = b
    elif not r["view_all"]:
        q["branch"] = {"$in": sorted(set(r["maker_stores"]) | set(r["approver_stores"]))}
    if status == "pending":
        q["status"] = {"$in": ["pending_director", "pending_hr"]}
    elif status:
        q["status"] = status
    rows = await db[CHANGES].find(q, {"_id": 0}).sort("requested_at", -1).limit(limit).to_list(limit)
    return {"changes": rows}


async def swap_allowed(eid: str) -> bool:
    """pt.634 — Permission Center → My Duty → 'Swap duty' (ticked for every role unless HR unticks it)."""
    from helpers.permissions import verify_permission
    return await verify_permission(str(eid), "my_duty", "swap")


@router.get("/my-duty")
async def my_duty(employee_id: str = Query(...), date_from: Optional[str] = None, days: int = 14):
    from helpers.permissions import verify_permission
    if not await verify_permission(employee_id, "my_duty", "view"):   # pt.634 — Permission Center → My Duty
        raise HTTPException(403, "My Duty is switched off for you — ask HR if you need it")
    today = _uae_today()
    start = _d(date_from) if date_from else today - timedelta(days=today.weekday())
    span = [(start + timedelta(days=i)).isoformat() for i in range(max(1, min(days, 31)))]
    shifts = {s["shift_id"]: s for s in await _shifts()}
    u = await _user(employee_id)
    out = []
    rosters = await db[ROSTERS].find({"status": "published", "date_from": {"$lte": span[-1]}, "date_to": {"$gte": span[0]}, f"entries.{employee_id}": {"$exists": True}}, {"_id": 0, "roster_id": 1, "branch": 1, "days": 1, f"entries.{employee_id}": 1, "version": 1}).to_list(10)
    pending_dates = set()
    async for ch in db[CHANGES].find({"status": {"$in": ["pending_director", "pending_hr"]}, "items.employee_id": employee_id}, {"_id": 0, "items": 1}):
        pending_dates |= {it["date"] for it in ch["items"] if it["employee_id"] == employee_id}
    for d in span:
        code, branch = None, None
        for rs in rosters:
            if d in rs["days"]:
                code = (rs["entries"].get(employee_id) or {}).get(d)
                branch = rs["branch"]
                break
        sh = shifts.get(code) if code else None
        out.append({"date": d, "dow": _d(d).strftime("%a"), "is_today": d == today.isoformat(), "code": code, "label": _code_label(code, shifts) if code else None,
                    "slots": (sh or {}).get("slots") if sh else None, "shift_name": (sh or {}).get("name") if sh else ("Weekly off" if code == OFF else ("Leave" if code == LEAVE else None)),
                    "branch": branch, "published": bool(code), "change_pending": d in pending_dates})
    return {"employee_id": employee_id, "name": u.get("name"), "branch": normalize_branch(u.get("branch_id") or ""), "from": span[0], "to": span[-1], "days": out, "has_roster": any(x["code"] for x in out),
            "can_swap": await swap_allowed(employee_id)}


@router.get("/history")
async def history(employee_id: str = Query(...), branch: Optional[str] = None, weeks: int = 8, staff_id: Optional[str] = None):
    r = await role_of(employee_id)
    since = (_uae_today() - timedelta(weeks=max(1, min(weeks, 52)))).isoformat()
    q: dict = {"at": {"$gte": since}}
    if branch:
        b = normalize_branch(branch)
        if not _can_view(r, b):
            raise HTTPException(403, "Not your store")
        q["branch"] = b
    elif not r["view_all"]:
        q["branch"] = {"$in": sorted(set(r["maker_stores"]) | set(r["approver_stores"]))}
    if staff_id:
        q["employee_id"] = staff_id
    rows = await db[HISTORY].find(q, {"_id": 0}).sort("at", -1).to_list(2000)
    per: Dict[str, dict] = {}
    by_type: Dict[str, int] = {}
    for x in rows:
        t = history_type(x)
        x["reason_type"], x["reason_label"] = t, REASON_TYPES[t]
        by_type[t] = by_type.get(t, 0) + 1
        p = per.setdefault(x["employee_id"], {"employee_id": x["employee_id"], "name": x.get("name"), "branch": x["branch"], "changes": 0, "last_at": x["at"], "reasons": []})
        p["changes"] += 1
        if len(p["reasons"]) < 5:
            p["reasons"].append(f"{_nice(x['date'])}: {x['from_code'] or '—'} → {x['to_code'] or '—'} [{REASON_TYPES[t]}] ({x['reason']})")
    staff_rows = sorted(per.values(), key=lambda p: -p["changes"])
    return {"since": since, "staff": staff_rows, "items": rows[:300], "total": len(rows),
            "by_type": [{"type": t, "label": REASON_TYPES[t], "changes": n} for t, n in sorted(by_type.items(), key=lambda kv: -kv[1])]}


# ───────────────────────── 8 pm reminder of tomorrow's duty ─────────────────────────
async def send_tomorrow_reminders(force: bool = False) -> dict:
    tomorrow = (_uae_today() + timedelta(days=1)).isoformat()
    if not force and await db[REMINDER_LOG].find_one({"date": tomorrow}):
        return {"skipped": "already sent", "date": tomorrow}
    shifts = {x["shift_id"]: x for x in await _shifts()}
    sent = 0
    async for rs in db[ROSTERS].find({"status": "published", "date_from": {"$lte": tomorrow}, "date_to": {"$gte": tomorrow}}, {"_id": 0, "branch": 1, "entries": 1}):
        for eid, row in (rs.get("entries") or {}).items():
            code = row.get(tomorrow)
            if not code:
                continue
            txt = f"Tomorrow {_nice(tomorrow)} at {rs['branch']}: {_code_label(code, shifts)}"
            await _wa(eid, "Duty reminder — " + txt, "duty_reminder")
            sent += 1
    await db[REMINDER_LOG].update_one({"date": tomorrow}, {"$set": {"date": tomorrow, "sent": sent, "at": _now(), "forced": force}}, upsert=True)
    return {"date": tomorrow, "sent": sent}


@router.post("/reminders/send-now")
async def reminders_send_now(body: ActIn):
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner")
    return await send_tomorrow_reminders(force=True)


# ───────────────────────── pt.445 · Monday weekly-off reminder to store managers ─────────────────────────
async def weekly_off_nudge(force: bool = False, dry_run: bool = False, today: Optional[date] = None) -> dict:
    """Every Monday (wo_nudge_time_uae, default 10:00): one WhatsApp + in-app note per store to its managers naming the staff
    who still have no fixed weekly off. Stores where everyone has one get nothing — the reminder stops by itself."""
    today = today or _uae_today()
    key = f"wo_nudge:{today.isoformat()}"
    if not force and await db[REMINDER_LOG].find_one({"key": key}):
        return {"skipped": "already sent", "date": today.isoformat()}
    log_key = key if not force else f"wo_nudge_manual:{_now()[:16]}"
    if not dry_run:
        await db[REMINDER_LOG].update_one({"key": log_key}, {"$set": {"key": log_key, "date": today.isoformat(), "at": _now(), "forced": force, "started": True}}, upsert=True)
    s = await get_settings()
    stores: Dict[str, dict] = {}
    sent: Dict[str, List[str]] = {}
    for b in await _all_stores(s):
        staff = await _staff(b)
        missing = [x for x in staff if not x.get("weekly_off")]
        if not staff or not missing:
            continue
        names = [x.get("name") or x["employee_id"] for x in missing]
        text = (f"Weekly offs · {b}: {len(missing)} of {len(staff)} staff still have no fixed weekly off — "
                + ", ".join(names[:12]) + (f" +{len(names) - 12} more" if len(names) > 12 else "")
                + ". Set them in Nishka One → Admin Portal → Duty Roster → Weekly offs (new rosters then start with the OFF already placed).")
        recipients = await _store_makers(b, s)
        stores[b] = {"missing": len(missing), "staff": len(staff), "people": [x["employee_id"] for x in missing], "text": text, "recipients": recipients}
        sent[b] = []
        for mk in recipients:
            if not dry_run:
                await _notify(mk, f"Weekly offs still missing · {b}", text, "duty_wo_nudge")
            sent[b].append(mk)
    if not dry_run:
        await db[REMINDER_LOG].update_one({"key": log_key}, {"$set": {"sent": sent, "done": _now(), "stores": {b: {k: v for k, v in x.items() if k != "text"} for b, x in stores.items()}}})
    nxt = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
    return {"date": today.isoformat(), "next_monday": nxt.isoformat(), "stores": stores, "sent": sent, "dry_run": dry_run, "all_set": not stores}


class RunNowIn(BaseModel):
    employee_id: str
    dry_run: bool = False


@router.post("/weekly-off/nudge/run-now")
async def weekly_off_nudge_now(body: RunNowIn):
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner")
    return await weekly_off_nudge(force=True, dry_run=body.dry_run)


# ───────────────────────── pt.445 · roster edits list + Monday digest to HR ─────────────────────────
async def _edits(since: str, branches: Optional[List[str]] = None) -> dict:
    """Approved edits of published weeks (history rows EDIT-n) grouped per roster → per edit (who, approved by, when, what)."""
    q: dict = {"at": {"$gte": since}, "change_id": {"$regex": "^EDIT-"}}
    if branches is not None:
        q["branch"] = {"$in": branches}
    rows = await db[HISTORY].find(q, {"_id": 0}).sort("at", 1).to_list(5000)
    rosters: Dict[str, dict] = {}
    for x in rows:
        ro = rosters.setdefault(x["roster_id"], {"roster_id": x["roster_id"], "branch": x["branch"], "edits": {}, "cells": 0, "people": set()})
        e = ro["edits"].setdefault(x["change_id"], {"change_id": x["change_id"], "n": int(x["change_id"].split("-")[-1] or 0), "by": x.get("requested_by"), "by_name": x.get("requested_by_name"),
                                                     "approved_by": x.get("approved_by"), "approved_by_name": x.get("approved_by_name"), "at": x["at"], "note": x.get("reason"), "cells": 0, "people": set(), "lines": []})
        e["cells"] += 1
        e["people"].add(x["employee_id"])
        ro["cells"] += 1
        ro["people"].add(x["employee_id"])
        if len(e["lines"]) < 12:
            e["lines"].append(f"{x.get('name') or x['employee_id']} · {_nice(x['date'])}: {x.get('from_code') or '—'} → {x.get('to_code') or '—'}")
    ids = list(rosters.keys())
    meta = {d["roster_id"]: d async for d in db[ROSTERS].find({"roster_id": {"$in": ids}}, {"_id": 0, "roster_id": 1, "date_from": 1, "date_to": 1, "edit_count": 1, "status": 1, "created_by_name": 1})}
    trash = {t["doc"]["roster_id"]: t async for t in db[TRASH].find({"kind": "roster", "doc.roster_id": {"$in": ids}}, {"_id": 0, "doc.roster_id": 1, "doc.date_from": 1, "doc.date_to": 1, "doc.edit_count": 1})}
    out = []
    for rid, ro in rosters.items():
        m = meta.get(rid) or (trash.get(rid) or {}).get("doc") or {}
        edits = sorted(ro["edits"].values(), key=lambda e: e["n"])
        for e in edits:
            e["people"] = len(e["people"])
        out.append({"roster_id": rid, "branch": ro["branch"], "date_from": m.get("date_from"), "date_to": m.get("date_to"), "deleted": rid not in meta,
                    "edit_count": int(m.get("edit_count") or len(edits)), "edits_in_window": len(edits), "cells": ro["cells"], "people": len(ro["people"]), "edits": edits})
    out.sort(key=lambda r: (r["edits"][-1]["at"] if r["edits"] else ""), reverse=True)
    return {"since": since, "rosters": out, "total_edits": sum(r["edits_in_window"] for r in out), "stores": sorted({r["branch"] for r in out})}


@router.get("/edits")
async def edits(employee_id: str = Query(...), weeks: int = 4, branch: Optional[str] = None):
    """pt.445 — HR / owner: every approved edit of a published week; store heads and managers: their stores."""
    r = await role_of(employee_id)
    since = (_uae_today() - timedelta(weeks=max(1, min(weeks, 52)))).isoformat()
    scope: Optional[List[str]] = None if r["view_all"] else sorted(set(r["maker_stores"]) | set(r["approver_stores"]))
    if branch:
        b = normalize_branch(branch)
        if not _can_view(r, b):
            raise HTTPException(403, "Not your store")
        scope = [b]
    elif scope == []:
        raise HTTPException(403, "Only HR / owner / store heads")
    return await _edits(since, scope)


def _digest_lines(d: dict) -> List[str]:
    lines = []
    for ro in d["rosters"]:
        wk = f"{_nice(ro['date_from'])}–{_nice(ro['date_to'])}" if ro.get("date_from") else ro["roster_id"]
        who = "; ".join(f"edit {e['n']} by {e['by_name'] or e['by'] or '?'} (ok {e['approved_by_name'] or e['approved_by'] or '?'}, {e['cells']} day(s), {e['people']} staff)" for e in ro["edits"])
        lines.append(f"{ro['branch']} {wk}: edited {ro['edit_count']}× in total — {who}" + (" — roster since deleted" if ro.get("deleted") else ""))
    return lines


async def edit_digest(force: bool = False, dry_run: bool = False, today: Optional[date] = None) -> dict:
    """Every Monday (edit_digest_time_uae, default 09:30): HR + owner get WhatsApp + in-app + e-mail listing last week's roster edits."""
    today = today or _uae_today()
    key = f"edit_digest:{today.isoformat()}"
    if not force and await db[REMINDER_LOG].find_one({"key": key}):
        return {"skipped": "already sent", "date": today.isoformat()}
    log_key = key if not force else f"edit_digest_manual:{_now()[:16]}"
    if not dry_run:
        await db[REMINDER_LOG].update_one({"key": log_key}, {"$set": {"key": log_key, "date": today.isoformat(), "at": _now(), "forced": force, "started": True}}, upsert=True)
    s = await get_settings()
    since = (today - timedelta(days=7)).isoformat()
    d = await _edits(since)
    lines = _digest_lines(d)
    head = f"Duty roster edits {_nice(since)} → {_nice(today.isoformat())}: {d['total_edits']} edit(s) on {len(d['rosters'])} roster(s) across {len(d['stores'])} store(s)."
    text = head + ("\n" + "\n".join(lines) if lines else " No published week was edited.")
    recipients = sorted(set(s.get("hr_approvers") or DEFAULT_HR) | {"007"})
    html = f"<p><b>{head}</b></p>" + ("<ul>" + "".join(f"<li>{ln}</li>" for ln in lines) + "</ul>" if lines else "<p>No published week was edited.</p>") + "<p>Full list: Nishka One → Admin Portal → Duty Roster → Edits.</p>"
    emails: List[str] = []
    for eid in recipients:
        u = await _user(eid)
        if u and u.get("email"):
            emails.append(u["email"])
    if not dry_run:
        for eid in recipients:
            await _notify(eid, "Weekly roster edit digest", text, "duty_edit_digest")
        if emails:
            try:
                from routes.email_service import send_email
                await send_email(emails, f"Duty roster edits — week to {_nice(today.isoformat())}", html)
            except Exception as e:  # noqa: BLE001
                logger.warning("[duty-roster] edit digest e-mail failed: %s", e)
        await db[REMINDER_LOG].update_one({"key": log_key}, {"$set": {"sent": recipients, "emails": emails, "edits": d["total_edits"], "done": _now()}})
    return {"date": today.isoformat(), "since": since, "recipients": recipients, "emails": emails, "total_edits": d["total_edits"], "rosters": len(d["rosters"]), "text": text, "dry_run": dry_run}


@router.post("/edits/digest/run-now")
async def edit_digest_now(body: RunNowIn):
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner")
    return await edit_digest(force=True, dry_run=body.dry_run)


async def _reminder_loop():
    logger.info("[duty-roster] reminder loop started")
    while True:
        try:
            s = await get_settings()
            now = datetime.now(timezone.utc) + timedelta(hours=4)
            if s.get("reminder_enabled", True) and _past(now, s.get("reminder_time_uae") or "20:00", 20, 0):
                await send_tomorrow_reminders()
            if s.get("attendance_alerts_enabled", True):
                if _past(now, s.get("attendance_alert_morning") or "09:00", 9, 0):
                    await send_attendance_alerts("yesterday")
                if _past(now, s.get("attendance_alert_live") or "11:00", 11, 0):
                    await send_attendance_alerts("today")
            await swap_housekeeping(s)
            from routes.duty_roster_cover import sick_note_housekeeping  # pt.535 — 24 h reminder · 48 h → unpaid + HR told
            await sick_note_housekeeping()
            if now.day == 1 and _past(now, s.get("wo_digest_time_uae") or "09:00", 9, 0):
                await weekly_off_digest()
            if now.weekday() == 0 and s.get("owed_nudge_enabled", True) and _past(now, s.get("owed_nudge_time_uae") or "11:00", 11, 0):
                await owed_off_nudge()
            if now.weekday() == 0 and s.get("wo_nudge_enabled", True) and _past(now, s.get("wo_nudge_time_uae") or "10:00", 10, 0):
                await weekly_off_nudge()
            if now.weekday() == 0 and s.get("edit_digest_enabled", True) and _past(now, s.get("edit_digest_time_uae") or "09:30", 9, 30):
                await edit_digest()
        except Exception as e:  # noqa: BLE001
            logger.error("[duty-roster] reminder loop error: %s", e)
        await asyncio.sleep(60)


def _past(now: datetime, hhmm: str, dh: int, dm: int) -> bool:
    try:
        hh, mm = [int(x) for x in hhmm.split(":")]
    except Exception:  # noqa: BLE001
        hh, mm = dh, dm
    return now.hour > hh or (now.hour == hh and now.minute >= mm)


def start_duty_reminder_scheduler():
    asyncio.ensure_future(_reminder_loop())


# ───────────────────────── pt.416 · shift swaps (staff ↔ staff, store manager approves) ─────────────────────────
SWAPS = "duty_roster_swaps"


class SwapIn(BaseModel):
    employee_id: str
    my_date: str
    colleague_id: str
    their_date: Optional[str] = None
    reason: Optional[str] = ""


async def _store_makers(branch: str, settings: dict) -> List[str]:
    """Store managers who may approve swaps: Settings makers + Portal Access → Duty Roster holders + Branch-Management manager."""
    ids = set((settings.get("store_roles") or {}).get(branch, {}).get("makers") or [])
    live = {} if _TEST_SCOPE.get() else {"is_test_account": {"$ne": True}}
    async for u in db.users.find({"is_active": {"$ne": False}, "portal_access": "duty-roster", **live}, {"_id": 0, "employee_id": 1, "branch_id": 1, "portal_branches": 1}):
        scope = [normalize_branch(b) for b in (u.get("portal_branches") or []) if b] or [normalize_branch(u.get("branch_id") or "")]
        if branch in scope:
            ids.add(u["employee_id"])
    m = ((await _branch_masters()).get(branch) or {}).get("manager_id")
    if m:
        ids.add(m)
    async for u in db.users.find({"is_active": {"$ne": False}, "branch_id": _branch_q(branch), "designation": {"$in": list(MAKER_DESIGNATIONS)}, **live}, {"_id": 0, "employee_id": 1}):
        ids.add(u["employee_id"])
    return sorted(ids)


async def _published_covering(branch: str, day: str) -> Optional[dict]:
    return await db[ROSTERS].find_one({"branch": branch, "status": "published", "date_from": {"$lte": day}, "date_to": {"$gte": day}}, {"_id": 0})


def _swap_plan(a: str, b: str, my_date: str, their_date: str, ra: dict, rb: dict) -> dict:
    """Exchange A's and B's codes on my_date (and on their_date when different)."""
    ea, eb = ra.get("entries") or {}, rb.get("entries") or {}
    before = {"my_date": {a: (ea.get(a) or {}).get(my_date) or "", b: (ea.get(b) or {}).get(my_date) or ""},
              "their_date": {a: (eb.get(a) or {}).get(their_date) or "", b: (eb.get(b) or {}).get(their_date) or ""}}
    after = {"my_date": {a: before["my_date"][b], b: before["my_date"][a]},
             "their_date": {a: before["their_date"][b], b: before["their_date"][a]}}
    return {"before": before, "after": after}


@router.get("/colleagues")
async def colleagues(employee_id: str = Query(...), date_from: Optional[str] = None, days: int = 14):
    """Store mates + their published duty per day — the picker for a swap request."""
    u = await _user(employee_id)
    if not u:
        raise HTTPException(404, "Unknown employee")
    branch = normalize_branch(u.get("branch_id") or "")
    today = _uae_today()
    start = _d(date_from) if date_from else today - timedelta(days=today.weekday())
    span = [(start + timedelta(days=i)).isoformat() for i in range(max(1, min(days, 31)))]
    shifts = {s["shift_id"]: s for s in await _shifts()}
    rosters = await db[ROSTERS].find({"branch": branch, "status": "published", "date_from": {"$lte": span[-1]}, "date_to": {"$gte": span[0]}}, {"_id": 0, "days": 1, "entries": 1}).to_list(10)
    out = []
    for s in await _staff(branch):
        if s["employee_id"] == employee_id:
            continue
        duties = {}
        for rs in rosters:
            row = (rs.get("entries") or {}).get(s["employee_id"]) or {}
            for d in rs["days"]:
                if d in span and row.get(d):
                    sh = shifts.get(row[d])
                    duties[d] = {"code": row[d], "short": "OFF" if row[d] == OFF else ("Leave" if row[d] == LEAVE else ((sh or {}).get("name") or row[d]).replace(" SHIFT", "").title()),
                                 "slots": (sh or {}).get("slots") if sh else None}
        if duties:
            out.append({**s, "duties": duties})
    return {"branch": branch, "from": span[0], "to": span[-1], "days": span, "colleagues": out}


@router.post("/swaps")
async def create_swap(body: SwapIn):
    a, b = body.employee_id, body.colleague_id
    if a == b:
        raise HTTPException(400, "Pick a colleague")
    ua, ub = await _user(a), await _user(b)
    if not ua or not ub:
        raise HTTPException(404, "Unknown employee")
    if not await swap_allowed(a):   # pt.634 — Permission Center → My Duty → Swap duty
        raise HTTPException(403, "Duty swaps are switched off for you — ask HR if you need one")
    if not await swap_allowed(b):
        raise HTTPException(400, f"{ub.get('name')} cannot take part in duty swaps — pick another colleague")
    branch = normalize_branch(ua.get("branch_id") or "")
    if normalize_branch(ub.get("branch_id") or "") != branch:
        raise HTTPException(400, "Swaps are only possible with colleagues of your own store")
    try:
        my_date, their_date = _d(body.my_date).isoformat(), _d(body.their_date or body.my_date).isoformat()
    except Exception:
        raise HTTPException(400, "Dates must be YYYY-MM-DD")
    today = _uae_today().isoformat()
    if my_date < today or their_date < today:
        raise HTTPException(400, "Past days cannot be swapped")
    ra, rb = await _published_covering(branch, my_date), await _published_covering(branch, their_date)
    if not ra or not rb:
        raise HTTPException(400, "Both days must be on a published duty roster")
    plan = _swap_plan(a, b, my_date, their_date, ra, rb)
    if not plan["before"]["my_date"][a]:
        raise HTTPException(400, f"You have no duty on {_nice(my_date)}")
    if not plan["before"]["their_date"][b]:
        raise HTTPException(400, f"{ub.get('name')} has no duty on {_nice(their_date)}")
    if plan["before"] == plan["after"]:
        raise HTTPException(400, "You both already have the same duty — nothing to swap")
    s = await get_settings()
    blocked = set(s.get("off_blocked_days") or [])
    for key, day in (("my_date", my_date), ("their_date", their_date)):
        for who, code in plan["after"][key].items():
            if code == OFF and DOW[_d(day).weekday()] in blocked:
                raise HTTPException(422, f"This would put {ua.get('name') if who == a else ub.get('name')} on weekly off on {_nice(day)} — {_d(day).strftime('%A')}s are blocked")
    pend = {"status": {"$in": ["pending_colleague", "pending_manager"]}, "branch": branch,
            "$and": [{"$or": [{"requester": {"$in": [a, b]}}, {"colleague": {"$in": [a, b]}}]}, {"$or": [{"my_date": {"$in": [my_date, their_date]}}, {"their_date": {"$in": [my_date, their_date]}}]}]}
    if await db[SWAPS].find_one(pend):
        raise HTTPException(409, "A swap involving one of you on that day is already waiting")
    shifts = {x["shift_id"]: x for x in await _shifts()}
    same = my_date == their_date
    you_take, they_take = plan["after"]["my_date" if same else "their_date"][b], plan["after"]["my_date"][a]
    doc = {"swap_id": f"DRS-{uuid.uuid4().hex[:8].upper()}", "branch": branch, "requester": a, "requester_name": ua.get("name"), "colleague": b, "colleague_name": ub.get("name"),
           "my_date": my_date, "their_date": their_date, "roster_ids": sorted({ra["roster_id"], rb["roster_id"]}), **plan, "reason": (body.reason or "").strip(),
           "status": "pending_colleague", "requested_at": _now(), "trail": [{"step": "requested", "by": a, "name": ua.get("name"), "at": _now()}]}
    await db[SWAPS].insert_one(dict(doc))
    await _notify(b, "Shift swap request", f"{ua.get('name')} asks to swap: you take {_code_label(you_take, shifts) if you_take else 'no duty'} on {_nice(their_date)}, they take {_code_label(they_take, shifts) if they_take else 'no duty'} on {_nice(my_date)}"
                  + (f". Reason: {doc['reason']}" if doc["reason"] else "") + ". Accept or decline in the app → My Duty.", "duty_swap")
    return doc


def _swap_decider(r: dict, sw: dict) -> bool:
    """Store manager (maker) or Store Director / owner of the store — never a party to the swap (unless owner)."""
    if r["employee_id"] in (sw["requester"], sw["colleague"]) and not r["is_owner"]:
        return False
    return _can_plan(r, sw["branch"]) or _can_approve(r, sw["branch"])


def _swap_can(sw: dict, r: dict) -> dict:
    eid, is_manager = r["employee_id"], _swap_decider(r, sw)
    return {"accept": sw["status"] == "pending_colleague" and eid == sw["colleague"], "decline": sw["status"] == "pending_colleague" and eid == sw["colleague"],
            "cancel": sw["status"] in ("pending_colleague", "pending_manager") and eid == sw["requester"],
            "approve": sw["status"] == "pending_manager" and is_manager, "reject": sw["status"] == "pending_manager" and is_manager}


@router.get("/swaps")
async def list_swaps(employee_id: str = Query(...), scope: str = "mine", status: Optional[str] = None, branch: Optional[str] = None, limit: int = 40):
    r = await role_of(employee_id)
    q: dict = {}
    if scope == "manage":
        if branch:
            bb = normalize_branch(branch)
            if not (_can_plan(r, bb) or _can_approve(r, bb) or r["view_all"]):
                raise HTTPException(403, "Not your store")
            q["branch"] = bb
        elif not r["view_all"]:
            q["branch"] = {"$in": sorted(set(r["maker_stores"]) | set(r["approver_stores"]))}
        if not _TEST_SCOPE.get():   # pt.635 — QA test swaps are only ever listed for QA accounts
            q["requester"] = {"$nin": await db.users.distinct("employee_id", {"is_test_account": True})}
    else:
        q["$or"] = [{"requester": employee_id}, {"colleague": employee_id}]
    if status == "pending":
        q["status"] = {"$in": ["pending_colleague", "pending_manager"]}
    elif status == "history":   # pt.635 — My Duty → Swap history: the decided swaps, with who decided them
        from helpers.permissions import verify_permission
        if scope != "manage" and not await verify_permission(employee_id, "my_duty", "view"):
            raise HTTPException(403, "My Duty is switched off for you — ask HR if you need it")
        q["status"] = {"$in": list(SWAP_DONE)}
    elif status:
        q["status"] = status
    rows = await db[SWAPS].find(q, {"_id": 0}).sort("requested_at", -1).limit(limit).to_list(limit)
    return {"swaps": _decorate_swaps(rows, r, {x["shift_id"]: x for x in await _shifts()})}


SWAP_DONE = ("approved", "rejected", "declined", "cancelled")


def _swap_decision(sw: dict) -> Optional[dict]:
    """Who ended the swap, when and why: the store manager / director (approved, rejected), the colleague (declined), the requester (cancelled)."""
    st = sw.get("status")
    if st not in SWAP_DONE:
        return None
    last = next((t for t in reversed(sw.get("trail") or []) if t.get("step") == st), {})
    return {"step": st, "by": last.get("by") or sw.get("approved_by") or sw.get("rejected_by"), "by_name": sw.get("approved_by_name") if st == "approved" else last.get("name"),
            "at": sw.get(f"{st}_at") or last.get("at"), "reason": sw.get("reject_reason") or sw.get("decline_reason") or ""}


def _decorate_swaps(rows: List[dict], r: dict, shifts: Dict[str, dict]) -> List[dict]:
    eid = r["employee_id"]
    for sw in rows:
        sw["decision"] = _swap_decision(sw)
        sw["can"] = _swap_can(sw, r)
        sw["role"] = "requester" if sw["requester"] == eid else ("colleague" if sw["colleague"] == eid else "manager")
        sw["labels"] = {k: {who: _code_label(c, shifts) if c else "—" for who, c in v.items()} for k, v in sw["after"].items()}
        sw["labels_before"] = {k: {who: _code_label(c, shifts) if c else "—" for who, c in v.items()} for k, v in sw["before"].items()}
    return rows


FREQUENT_SWAPS = 3   # pt.636 — a 'frequent swapper': 3 or more approved swaps in one month


def swap_people(rows: List[dict]) -> List[dict]:
    """Per person: approved swaps (requester and colleague both count), asked / not approved / withdrawn / waiting, last swap — most swaps first, 'frequent' from 3."""
    people: Dict[str, dict] = {}

    def person(eid: str, name: Optional[str], store: str) -> dict:
        return people.setdefault(eid, {"employee_id": eid, "name": name or eid, "branch": store, "swaps": 0, "asked": 0, "not_approved": 0, "withdrawn": 0, "waiting": 0, "last_day": ""})

    for sw in rows:
        a, st = person(sw["requester"], sw.get("requester_name"), sw["branch"]), sw.get("status")
        a["asked"] += 1
        if st == "approved":
            for x in (a, person(sw["colleague"], sw.get("colleague_name"), sw["branch"])):
                x["swaps"] += 1
                x["last_day"] = max(x["last_day"], sw["my_date"])
        elif st in ("rejected", "declined"):
            a["not_approved"] += 1
        elif st in ("cancelled", "expired"):
            a["withdrawn"] += 1
        else:
            a["waiting"] += 1
    out = sorted(people.values(), key=lambda x: (-x["swaps"], -x["asked"], x["name"]))
    for x in out:
        x["frequent"] = x["swaps"] >= FREQUENT_SWAPS
    return out


@router.get("/swap-summary")
async def swap_summary(employee_id: str = Query(...), month: Optional[str] = None, branch: Optional[str] = None):
    """pt.636 — swaps per person in one month (by the duty day swapped): store managers / Store Directors for their stores, HR / owner for every store."""
    r = await role_of(employee_id)
    mine = sorted(set(r["maker_stores"]) | set(r["approver_stores"]))
    if not (r["view_all"] or mine):
        raise HTTPException(403, "The swap summary is for store managers, Store Directors and HR")
    m = (month or _uae_today().isoformat()[:7]).strip()
    try:
        datetime.strptime(m + "-01", "%Y-%m-%d")
        assert len(m) == 7
    except (ValueError, AssertionError):
        raise HTTPException(400, "Month must be YYYY-MM")
    q: dict = {"my_date": {"$gte": f"{m}-01", "$lte": f"{m}-31"}}
    bb = normalize_branch(branch) if branch else ""
    if bb:
        if not (r["view_all"] or bb in mine):
            raise HTTPException(403, "Not your store")
        q["branch"] = bb
    elif not r["view_all"]:
        q["branch"] = {"$in": mine}
    qa = await db.users.distinct("employee_id", {"is_test_account": True})
    q["requester"] = {"$in" if _TEST_SCOPE.get() else "$nin": qa}   # QA test swaps only ever count for QA accounts
    rows = await db[SWAPS].find(q, {"_id": 0, "before": 0, "after": 0, "trail": 0}).to_list(5000)
    out = swap_people(rows)
    return {"month": m, "branch": bb, "stores": (await _all_stores(r["settings"])) if r["view_all"] else mine, "all_stores": bool(r["view_all"]), "frequent_from": FREQUENT_SWAPS,
            "totals": {"requests": len(rows), "approved": sum(1 for s in rows if s.get("status") == "approved"), "people": len(out), "frequent": sum(1 for x in out if x["frequent"])},
            "people": out}


async def _swap_or_404(swap_id: str) -> dict:
    sw = await db[SWAPS].find_one({"swap_id": swap_id}, {"_id": 0})
    if not sw:
        raise HTTPException(404, "Swap not found")
    return sw


@router.post("/swaps/{swap_id}/accept")
async def accept_swap(swap_id: str, body: ActIn):
    sw = await _swap_or_404(swap_id)
    if body.employee_id != sw["colleague"]:
        raise HTTPException(403, "Only the colleague who was asked can accept")
    if sw["status"] != "pending_colleague":
        raise HTTPException(400, "Swap is already " + sw["status"].replace("_", " "))
    if not await swap_allowed(body.employee_id):   # pt.634
        raise HTTPException(403, "Duty swaps are switched off for you — you can decline this request")
    s = await get_settings()
    await db[SWAPS].update_one({"swap_id": swap_id}, {"$set": {"status": "pending_manager", "accepted_at": _now()}, "$push": {"trail": {"step": "accepted", "by": body.employee_id, "name": sw["colleague_name"], "at": _now()}}})
    managers = [m for m in await _store_makers(sw["branch"], s) if m not in (sw["requester"], sw["colleague"])]
    if not managers:  # the manager is a party to the swap → the Store Director decides
        managers = [m for m in ((s.get("store_roles") or {}).get(sw["branch"], {}).get("approvers") or []) if m not in (sw["requester"], sw["colleague"])] or sorted(OWNER_IDS - {"superadmin"})
    for m in managers:
        await _ask("roster_swap", swap_id, m, "Shift swap needs your approval", f"{sw['branch']}: {sw['requester_name']} ↔ {sw['colleague_name']} on {_nice(sw['my_date'])}" + (f" / {_nice(sw['their_date'])}" if sw["their_date"] != sw["my_date"] else "") + (f" — {sw['reason']}" if sw.get("reason") else "") + ".", ref_type="duty_roster_swap", notif="duty_swap_approval")
    await _notify(sw["requester"], "Swap accepted by colleague", f"{sw['colleague_name']} agreed — waiting for the store manager's approval.", "duty_swap", wa=False)
    return {"status": "pending_manager", "managers_notified": len(managers)}


@router.post("/swaps/{swap_id}/decline")
async def decline_swap(swap_id: str, body: ActIn):
    sw = await _swap_or_404(swap_id)
    if body.employee_id != sw["colleague"]:
        raise HTTPException(403, "Only the colleague who was asked can decline")
    if sw["status"] != "pending_colleague":
        raise HTTPException(400, "Swap is already " + sw["status"].replace("_", " "))
    await db[SWAPS].update_one({"swap_id": swap_id}, {"$set": {"status": "declined", "declined_at": _now(), "decline_reason": (body.reason or "").strip()}, "$push": {"trail": {"step": "declined", "by": body.employee_id, "name": sw["colleague_name"], "at": _now(), "reason": (body.reason or "").strip()}}})
    await _notify(sw["requester"], "Swap declined", f"{sw['colleague_name']} cannot swap {_nice(sw['my_date'])}" + (f": {body.reason.strip()}" if (body.reason or "").strip() else "") + ".", "duty_swap")
    return {"status": "declined"}


@router.post("/swaps/{swap_id}/cancel")
async def cancel_swap(swap_id: str, body: ActIn):
    sw = await _swap_or_404(swap_id)
    if body.employee_id != sw["requester"]:
        raise HTTPException(403, "Only the requester can cancel")
    if sw["status"] not in ("pending_colleague", "pending_manager"):
        raise HTTPException(400, "Swap is already " + sw["status"].replace("_", " "))
    await db[SWAPS].update_one({"swap_id": swap_id}, {"$set": {"status": "cancelled", "cancelled_at": _now()}, "$push": {"trail": {"step": "cancelled", "by": body.employee_id, "name": sw["requester_name"], "at": _now()}}})
    await _notify(sw["colleague"], "Swap request withdrawn", f"{sw['requester_name']} withdrew the swap for {_nice(sw['my_date'])}.", "duty_swap", wa=False)
    return {"status": "cancelled"}


@router.post("/swaps/{swap_id}/approve")
async def approve_swap(swap_id: str, body: ActIn):
    r = await role_of(body.employee_id)
    sw = await _swap_or_404(swap_id)
    if not _swap_decider(r, sw):
        raise HTTPException(403, "You are a party to this swap" if body.employee_id in (sw["requester"], sw["colleague"]) else "Only the store manager (or Store Director) approves shift swaps")
    if sw["status"] != "pending_manager":
        raise HTTPException(400, "Swap is " + sw["status"].replace("_", " "))
    a, b, my_date, their_date = sw["requester"], sw["colleague"], sw["my_date"], sw["their_date"]
    ra, rb = await _published_covering(sw["branch"], my_date), await _published_covering(sw["branch"], their_date)
    if not ra or not rb or _swap_plan(a, b, my_date, their_date, ra, rb)["before"] != sw["before"]:
        raise HTTPException(409, "The roster changed since this swap was requested — ask them to request again")
    now = _now()
    reason = f"Shift swap {sw['requester_name']} ↔ {sw['colleague_name']}" + (f": {sw['reason']}" if sw.get("reason") else "")
    touched: Dict[str, dict] = {}
    for key, day, rs in (("my_date", my_date, ra), ("their_date", their_date, rb)):
        if key == "their_date" and their_date == my_date:
            continue
        doc = touched.setdefault(rs["roster_id"], rs)
        entries = doc.setdefault("entries", {})
        for who in (a, b):
            frm, to = sw["before"][key][who], sw["after"][key][who]
            entries.setdefault(who, {})
            if to:
                entries[who][day] = to
            else:
                entries[who].pop(day, None)
            await db[HISTORY].insert_one({"branch": sw["branch"], "roster_id": rs["roster_id"], "change_id": sw["swap_id"], "employee_id": who, "name": sw["requester_name"] if who == a else sw["colleague_name"],
                                          "date": day, "from_code": frm, "to_code": to, "reason": reason, "reason_type": "swap", "kind": "swap", "requested_by": a, "requested_by_name": sw["requester_name"],
                                          "approved_by": body.employee_id, "approved_by_name": r["name"], "at": now})
            doc.setdefault("_cells", []).append((who, day, to))
    for rid, doc in touched.items():
        await db[ROSTERS].update_one({"roster_id": rid}, _rev_update(doc, doc.pop("_cells", []), {"entries": doc["entries"], "updated_at": now}, inc=2 if their_date == my_date else 4))
        await _announce(doc, changed_only={a, b}, headline="Duty roster changed (shift swap approved)")
    await db[SWAPS].update_one({"swap_id": swap_id}, {"$set": {"status": "approved", "approved_by": body.employee_id, "approved_by_name": r["name"], "approved_at": now}, "$push": {"trail": {"step": "approved", "by": body.employee_id, "name": r["name"], "at": now}}})
    return {"status": "approved", "rosters_updated": len(touched)}


@router.post("/swaps/{swap_id}/reject")
async def reject_swap(swap_id: str, body: ActIn):
    r = await role_of(body.employee_id)
    sw = await _swap_or_404(swap_id)
    if not _swap_decider(r, sw):
        raise HTTPException(403, "You are a party to this swap" if body.employee_id in (sw["requester"], sw["colleague"]) else "Only the store manager (or Store Director) decides on shift swaps")
    if sw["status"] != "pending_manager":
        raise HTTPException(400, "Swap is " + sw["status"].replace("_", " "))
    if not (body.reason or "").strip():
        raise HTTPException(400, "Please give a reason")
    await db[SWAPS].update_one({"swap_id": swap_id}, {"$set": {"status": "rejected", "rejected_by": body.employee_id, "rejected_at": _now(), "reject_reason": body.reason.strip()}, "$push": {"trail": {"step": "rejected", "by": body.employee_id, "name": r["name"], "at": _now(), "reason": body.reason.strip()}}})
    for who in (sw["requester"], sw["colleague"]):
        await _notify(who, "Shift swap not approved", f"{_nice(sw['my_date'])}: {body.reason.strip()} — {r['name']}", "duty_swap")
    return {"status": "rejected"}


# ───────────────────────── pt.416 · roster export (Excel / PDF for the staff room) ─────────────────────────
def _cell_text(code: str, shifts: Dict[str, dict]) -> str:
    if not code:
        return "—"
    if code == OFF:
        return "OFF"
    if code == LEAVE:
        return "LEAVE"
    sh = shifts.get(code)
    if not sh:
        return code
    return f"{(sh.get('name') or code).replace(' SHIFT', '').title()}\n" + " & ".join(f"{s.get('start')}–{s.get('end')}" for s in (sh.get("slots") or []))


_EXPORT_FILLS = ["DBEAFE", "DCFCE7", "EDE9FE", "FCE7F3", "E0F2FE", "FEF9C3"]


def _fill_for(code: str, shifts: List[dict]) -> str:
    if code == OFF:
        return "FEE2E2"
    if code == LEAVE:
        return "FEF3C7"
    for i, s in enumerate(shifts):
        if s["shift_id"] == code:
            return _EXPORT_FILLS[i % len(_EXPORT_FILLS)]
    return "FFFFFF"


@router.get("/rosters/{roster_id}/export")
async def export_roster(roster_id: str, employee_id: str = Query(...), format: str = "xlsx"):
    r = await role_of(employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_view(r, doc["branch"]):
        raise HTTPException(403, "Not your store")
    shifts = await _shifts()
    sidx = {s["shift_id"]: s for s in shifts}
    staff = await _staff(doc["branch"])
    title = f"Nishka Jewellery — Duty Roster — {doc['branch']} — {_nice(doc['date_from'])} → {_nice(doc['date_to'])}"
    sub = ("Published" if doc["status"] == "published" else doc["status"].replace("_", " ").upper() + " — NOT YET APPROVED") + (f" · v{doc.get('version')}" if doc.get("version") else "") + f" · printed {(_uae_today()).strftime('%d/%m/%Y')} by {r['name']}"
    header = ["Staff", "Designation"] + [_d(d).strftime("%a %d/%m") for d in doc["days"]]
    rows = [[s.get("name") or s["employee_id"], s.get("designation") or ""] + [(doc.get("entries") or {}).get(s["employee_id"], {}).get(d) or "" for d in doc["days"]] for s in staff]
    fname = f"Duty-Roster-{doc['branch'].replace(' ', '')}-{doc['date_from']}"
    import io
    from fastapi.responses import StreamingResponse
    if format == "pdf":
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        buf = io.BytesIO()
        pdf = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm, topMargin=10 * mm, bottomMargin=10 * mm, title=title)
        st = getSampleStyleSheet()
        body_style = st["BodyText"]
        body_style.fontSize = 7.5
        body_style.leading = 9
        data = [header] + [[Paragraph(f"<b>{rw[0]}</b>", body_style), Paragraph(rw[1], body_style)] + [Paragraph(_cell_text(c, sidx).replace("\n", "<br/>"), body_style) for c in rw[2:]] for rw in rows]
        day_w = (277 * mm - 60 * mm - 38 * mm) / max(1, len(doc["days"]))
        t = Table(data, colWidths=[60 * mm, 38 * mm] + [day_w] * len(doc["days"]), repeatRows=1)
        style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, 0), 8),
                 ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (2, 1), (-1, -1), "CENTER")]
        for ri, rw in enumerate(rows, start=1):
            for ci, code in enumerate(rw[2:], start=2):
                style.append(("BACKGROUND", (ci, ri), (ci, ri), colors.HexColor("#" + _fill_for(code, shifts))))
        t.setStyle(TableStyle(style))
        legend = "   ".join([f"{(s.get('name') or '').replace(' SHIFT', '').title()}: " + " & ".join(f"{x.get('start')}–{x.get('end')}" for x in (s.get("slots") or [])) for s in shifts] + ["OFF = weekly off", "LEAVE = approved leave"])
        pdf.build([Paragraph(f"<b>{title}</b>", st["Title"]), Paragraph(sub, st["Normal"]), Spacer(1, 4 * mm), t, Spacer(1, 3 * mm), Paragraph(legend, body_style)])
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{fname}.pdf"'})
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Duty Roster"
    ws.append([title])
    ws.append([sub])
    ws.append([])
    ws.append(header)
    ws["A1"].font = Font(bold=True, size=13)
    for c in ws[4]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1E293B")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for rw in rows:
        ws.append([rw[0], rw[1]] + [_cell_text(c, sidx) for c in rw[2:]])
        ri = ws.max_row
        ws.cell(row=ri, column=1).font = Font(bold=True)
        for ci, code in enumerate(rw[2:], start=3):
            cell = ws.cell(row=ri, column=ci)
            cell.fill = PatternFill("solid", fgColor=_fill_for(code, shifts))
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[ri].height = 30
    ws.append([])
    for s in shifts:
        ws.append([(s.get("name") or "").title(), " & ".join(f"{x.get('start')}–{x.get('end')}" for x in (s.get("slots") or []))])
    ws.append(["OFF", "Weekly off"])
    ws.append(["LEAVE", "Approved leave"])
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 26
    for i in range(len(doc["days"])):
        ws.column_dimensions[chr(ord("C") + i) if i < 24 else "AA"].width = 15
    ws.freeze_panes = "C5"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{fname}.xlsx"'})


# ───────────────────────── pt.416 · attendance vs roster (late / missed) ─────────────────────────
UAE = timezone(timedelta(hours=4))


def _ci_uae(att: dict) -> Optional[datetime]:
    ci = att.get("check_in_time")
    if not ci:
        return None
    if isinstance(ci, str):
        try:
            ci = datetime.fromisoformat(ci.replace("Z", "+00:00"))
        except ValueError:
            return None
    if ci.tzinfo is None:
        # pt.503 — every check-in (machine or app) is stored as UTC; Mongo returns it without a zone
        return ci.replace(tzinfo=timezone.utc).astimezone(UAE)
    return ci.astimezone(UAE)


def _shift_start(code: str, shifts: Dict[str, dict]) -> Optional[str]:
    sh = shifts.get(code)
    if not sh or not sh.get("slots"):
        return None
    return min(s.get("start") for s in sh["slots"] if s.get("start"))


async def attendance_match(branch: str, day: str) -> dict:
    now = datetime.now(UAE)
    doc = await _published_covering(branch, day)
    if not doc:
        return {"branch": branch, "date": day, "no_roster": True, "rows": [], "summary": {}}
    shifts = {s["shift_id"]: s for s in await _shifts()}
    names = {s["employee_id"]: s for s in await _staff(branch)}
    ids = list((doc.get("entries") or {}).keys())
    atts = {a["employee_id"]: a async for a in db.attendance.find({"date": day, "employee_id": {"$in": ids}})}
    rows = []
    for eid, row in (doc.get("entries") or {}).items():
        code = row.get(day)
        if not code:
            continue
        st = names.get(eid) or {}
        att = atts.get(eid)
        ci = _ci_uae(att) if att else None
        base = {"employee_id": eid, "name": st.get("name") or eid, "designation": st.get("designation") or "", "code": code, "duty": _code_label(code, shifts), "check_in": ci.strftime("%H:%M") if ci else None,
                "source": (att or {}).get("source") or ("mobile" if att else None), "machine": bool((att or {}).get("machine_punches")),  # pt.503
                # pt.432 — geofence outcome of a mobile punch (away_from_store / store_pin_missing / other_store = flagged)
                "geo_status": (att or {}).get("geo_status"), "geo_flag": bool(att and att.get("geo_status") and att.get("geo_status") != "within_range"),
                "geo_distance_m": (att or {}).get("geo_distance_m")}
        if att and (att.get("status") == "on_leave") and not ci:  # HR-approved leave recorded in attendance
            rows.append({**base, "status": "on_leave", "late_min": 0})
            continue
        if code in (OFF, LEAVE):
            if ci:
                rows.append({**base, "status": "present_on_off", "late_min": 0})
            continue
        start = _shift_start(code, shifts)
        if not start:
            continue
        sched = datetime.combine(_d(day), datetime.strptime(start, "%H:%M").time(), UAE)
        base["shift_start"] = start
        if ci:
            late = int((ci - sched).total_seconds() // 60)
            rows.append({**base, "status": "late" if late > 0 else "on_time", "late_min": max(0, late)})
        elif now < sched:
            rows.append({**base, "status": "not_due", "late_min": 0})
        else:
            rows.append({**base, "status": "missed" if day < now.date().isoformat() else "not_arrived", "late_min": int((now - sched).total_seconds() // 60)})
    order = {"missed": 0, "not_arrived": 1, "late": 2, "present_on_off": 3, "on_time": 4, "not_due": 5, "on_leave": 6}
    rows.sort(key=lambda x: (order.get(x["status"], 9), -x.get("late_min", 0), x["name"]))
    summary = {k: sum(1 for x in rows if x["status"] == k) for k in order}
    due = [x for x in rows if x["status"] in ("missed", "not_arrived", "late", "on_time")]
    summary["sync_warning"] = bool(due) and not any(x["check_in"] for x in due)
    return {"branch": branch, "date": day, "roster_id": doc["roster_id"], "rows": rows, "summary": summary, "as_of": now.strftime("%H:%M")}


@router.get("/attendance-match")
async def attendance_match_api(employee_id: str = Query(...), branch: str = Query(...), date: Optional[str] = None):
    r = await role_of(employee_id)
    b = normalize_branch(branch)
    if not _can_view(r, b):
        raise HTTPException(403, "Not your store")
    day = date or (_uae_today() - timedelta(days=1)).isoformat()
    return await attendance_match(b, day)


def _alert_text(m: dict, which: str) -> Optional[str]:
    s = m.get("summary") or {}
    if m.get("no_roster"):
        return None
    if s.get("sync_warning"):
        return f"Attendance check {m['branch']} {_nice(m['date'])}: no punches received for any rostered staff — BioTime sync may be down."
    bad = [x for x in m["rows"] if x["status"] in ("missed", "not_arrived", "late")]
    if not bad:
        return None
    parts = []
    for x in bad[:12]:
        if x["status"] == "late":
            parts.append(f"⏰ {x['name']} late {x['late_min']} min ({x['check_in']} for {x['shift_start']})")
        elif x["status"] == "missed":
            parts.append(f"❌ {x['name']} no punch ({x['shift_start']} shift)")
        else:
            parts.append(f"❌ {x['name']} not arrived yet ({x['shift_start']} shift)")
    head = f"{'Yesterday' if which == 'yesterday' else 'Today'} {_nice(m['date'])} · {m['branch']} — {s.get('late', 0)} late, {s.get('missed', 0) + s.get('not_arrived', 0)} missing, {s.get('on_time', 0)} on time"
    return head + ": " + "; ".join(parts) + (f" (+{len(bad) - 12} more)" if len(bad) > 12 else "")


async def send_attendance_alerts(which: str, force: bool = False) -> dict:
    day = (_uae_today() - timedelta(days=1)).isoformat() if which == "yesterday" else _uae_today().isoformat()
    key = f"att-{which}-{day}"
    if not force and await db[REMINDER_LOG].find_one({"key": key}):
        return {"skipped": "already sent", "date": day}
    s = await get_settings()
    out = []
    for b in await db[ROSTERS].distinct("branch", {"status": "published", "date_from": {"$lte": day}, "date_to": {"$gte": day}}):
        m = await attendance_match(b, day)
        txt = _alert_text(m, which)
        if not txt:
            out.append({"branch": b, "sent": 0, "note": "all on time" if not m.get("no_roster") else "no roster"})
            continue
        rec = sorted(set(await _store_makers(b, s)) | set((s.get("store_roles") or {}).get(b, {}).get("approvers") or []))
        if (m.get("summary") or {}).get("sync_warning"):  # nobody punched → a sync problem for HR / owner, not the store manager
            rec = sorted(set(s.get("hr_approvers") or DEFAULT_HR))
        for eid in rec:
            await _notify(eid, "Attendance vs duty roster", txt, "duty_attendance")
        out.append({"branch": b, "sent": len(rec), "text": txt})
    await db[REMINDER_LOG].update_one({"key": key}, {"$set": {"key": key, "date": day, "which": which, "at": _now(), "forced": force, "result": out}}, upsert=True)
    return {"date": day, "which": which, "stores": out}


class AlertNowIn(BaseModel):
    employee_id: str
    which: str = "yesterday"


@router.post("/attendance-alerts/send-now")
async def attendance_alerts_send_now(body: AlertNowIn):
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner")
    return await send_attendance_alerts("today" if body.which == "today" else "yesterday", force=True)


# ───────────────────────── pt.417 · approved leave → roster (also after publication) ─────────────────────────
async def apply_leave_to_rosters(employee_id: str, start_date: str, end_date: str, leave_type: str = "", leave_id: str = "") -> dict:
    """Called when HR approves a leave: every roster covering those days gets LEAVE for the person. Published rosters
    are patched at once (version +1, history, staff + store manager informed); drafts are patched silently."""
    out = {"rosters": 0, "days": 0}
    try:
        a, b = _d(str(start_date)[:10]), _d(str(end_date)[:10])
    except Exception:  # noqa: BLE001
        return out
    s = await get_settings()
    shifts = {x["shift_id"]: x for x in await _shifts()}
    u = await _user(employee_id)
    async for doc in db[ROSTERS].find({"status": {"$ne": "rejected"}, "date_from": {"$lte": b.isoformat()}, "date_to": {"$gte": a.isoformat()}, "branch": normalize_branch(u.get("branch_id") or "")}, {"_id": 0}):
        entries = doc.get("entries") or {}
        row = entries.setdefault(employee_id, {})
        changed = []
        for d in doc["days"]:
            if a <= _d(d) <= b and row.get(d) != LEAVE:
                changed.append((d, row.get(d) or ""))
                row[d] = LEAVE
        if not changed:
            continue
        out["rosters"] += 1
        out["days"] += len(changed)
        patch = {"entries": entries, "updated_at": _now()}
        if doc["status"] == "published":
            reason = f"Approved leave{(' (' + leave_type + ')') if leave_type else ''}"
            for d, frm in changed:
                await db[HISTORY].insert_one({"branch": doc["branch"], "roster_id": doc["roster_id"], "change_id": leave_id or "leave", "employee_id": employee_id, "name": u.get("name"), "date": d,
                                              "from_code": frm, "to_code": LEAVE, "reason": reason, "reason_type": "approved_leave", "kind": "leave", "requested_by": "system", "requested_by_name": "Leave approval",
                                              "approved_by": "system", "approved_by_name": "HR leave approval", "at": _now()})
            await db[ROSTERS].update_one({"roster_id": doc["roster_id"]}, _rev_update(doc, [(employee_id, d, LEAVE) for d, _ in changed], patch, inc=len(changed)))
            days_txt = ", ".join(_nice(d) for d, _ in changed)
            await _notify(employee_id, "Duty roster updated — leave", f"{doc['branch']}: your approved leave is now on the roster ({days_txt}).", "duty_roster")
            for m in sorted(set(await _store_makers(doc["branch"], s)) | set((s.get("store_roles") or {}).get(doc["branch"], {}).get("approvers") or [])):
                await _notify(m, "Roster changed — approved leave", f"{doc['branch']}: {u.get('name')} is on leave {days_txt} — previous duty: " + ", ".join(_code_label(frm, shifts) if frm else "—" for _, frm in changed) + ". Arrange cover in the roster → Emergency cover if needed.", "duty_roster")
        else:
            await db[ROSTERS].update_one({"roster_id": doc["roster_id"]}, {"$set": patch})
            await _notify(doc["created_by"], "Draft roster updated — leave", f"{doc['branch']} {_nice(doc['date_from'])}–{_nice(doc['date_to'])}: {u.get('name')} now shows LEAVE on {', '.join(_nice(d) for d, _ in changed)}.", "duty_roster", wa=False)
    return out


# ───────────────────────── pt.417 · repeat late-comers (month pattern) ─────────────────────────
@router.get("/late-pattern")
async def late_pattern(employee_id: str = Query(...), branch: str = Query(...), month: Optional[str] = None, threshold: Optional[int] = None):
    r = await role_of(employee_id)
    b = normalize_branch(branch)
    if not _can_view(r, b):
        raise HTTPException(403, "Not your store")
    today = _uae_today()
    try:
        y, m = [int(x) for x in (month or today.strftime("%Y-%m")).split("-")]
        first = date(y, m, 1)
    except Exception:
        raise HTTPException(400, "month must be YYYY-MM")
    last = (date(y + (m // 12), (m % 12) + 1, 1) - timedelta(days=1))
    end = min(last, today)
    if end < first:
        return {"branch": b, "month": first.strftime("%Y-%m"), "from": first.isoformat(), "to": first.isoformat(), "threshold": int(threshold if threshold is not None else (r["settings"].get("late_repeat_threshold") or 3)),
                "days_checked": 0, "days_skipped_no_punches": 0, "repeat_count": 0, "total_lates": 0, "total_missed": 0, "staff": [], "future": True}
    thr = max(1, int(threshold if threshold is not None else (r["settings"].get("late_repeat_threshold") or 3)))
    per: Dict[str, dict] = {}
    checked, skipped = 0, 0
    d = first
    while d <= end:
        day = d.isoformat()
        mt = await attendance_match(b, day)
        d += timedelta(days=1)
        if mt.get("no_roster"):
            continue
        if (mt.get("summary") or {}).get("sync_warning"):
            skipped += 1
            continue
        checked += 1
        for x in mt["rows"]:
            p = per.setdefault(x["employee_id"], {"employee_id": x["employee_id"], "name": x["name"], "designation": x.get("designation") or "", "lates": 0, "late_minutes": 0, "worst_late": 0,
                                                   "missed": 0, "on_time": 0, "worked_on_off": 0, "late_dates": [], "missed_dates": []})
            if x["status"] == "late":
                p["lates"] += 1
                p["late_minutes"] += x["late_min"]
                p["worst_late"] = max(p["worst_late"], x["late_min"])
                p["late_dates"].append({"date": day, "late_min": x["late_min"], "check_in": x["check_in"], "shift_start": x.get("shift_start")})
            elif x["status"] == "missed":
                p["missed"] += 1
                p["missed_dates"].append(day)
            elif x["status"] == "on_time":
                p["on_time"] += 1
            elif x["status"] == "present_on_off":
                p["worked_on_off"] += 1
    rows = sorted(per.values(), key=lambda p: (-p["lates"], -p["late_minutes"], -p["missed"], p["name"]))
    for p in rows:
        p["repeat"] = p["lates"] >= thr
        p["avg_late"] = round(p["late_minutes"] / p["lates"]) if p["lates"] else 0
    return {"branch": b, "month": first.strftime("%Y-%m"), "from": first.isoformat(), "to": end.isoformat(), "threshold": thr, "days_checked": checked, "days_skipped_no_punches": skipped,
            "repeat_count": sum(1 for p in rows if p["repeat"]), "total_lates": sum(p["lates"] for p in rows), "total_missed": sum(p["missed"] for p in rows), "staff": rows}


# ───────────────────────── pt.417 · swap housekeeping: 24 h nudges + expiry ─────────────────────────
async def swap_housekeeping(settings: Optional[dict] = None, now: Optional[datetime] = None) -> dict:
    s = settings or await get_settings()
    now = now or datetime.now(timezone.utc)
    hours = int(s.get("swap_nudge_hours") or 24)
    today = (now + timedelta(hours=4)).date().isoformat()
    out = {"expired": 0, "nudged": 0}
    async for sw in db[SWAPS].find({"status": {"$in": ["pending_colleague", "pending_manager"]}}, {"_id": 0}):
        if sw["my_date"] < today or sw["their_date"] < today:
            await db[SWAPS].update_one({"swap_id": sw["swap_id"]}, {"$set": {"status": "expired", "expired_at": _now()}, "$push": {"trail": {"step": "expired", "by": "system", "at": _now()}}})
            await _notify(sw["requester"], "Swap request expired", f"Nobody answered before {_nice(min(sw['my_date'], sw['their_date']))} — the swap with {sw['colleague_name']} is closed.", "duty_swap")
            out["expired"] += 1
            continue
        base = sw.get("last_nudged_at") or (sw.get("accepted_at") if sw["status"] == "pending_manager" else sw.get("requested_at"))
        try:
            base_dt = datetime.fromisoformat(base)
        except Exception:  # noqa: BLE001
            continue
        if base_dt.tzinfo is None:
            base_dt = base_dt.replace(tzinfo=timezone.utc)
        if now - base_dt < timedelta(hours=hours):
            continue
        when = f"{_nice(sw['my_date'])}" + (f" / {_nice(sw['their_date'])}" if sw["their_date"] != sw["my_date"] else "")
        if sw["status"] == "pending_colleague":  # pt.508 — reminders never go on WhatsApp (in-app only)
            await _notify(sw["colleague"], "Reminder — shift swap waiting for you", f"{sw['requester_name']} is still waiting for your answer on the swap for {when}. Accept or decline in the app → My Duty.", "duty_swap", wa=False)
        else:  # pt.508 — the approver's reminder is the approval engine's 48 h e-mail
            continue
        await db[SWAPS].update_one({"swap_id": sw["swap_id"]}, {"$set": {"last_nudged_at": _now()}, "$inc": {"nudges": 1}})
        out["nudged"] += 1
    return out


@router.post("/swaps/housekeeping/run-now")
async def swaps_housekeeping_now(body: ActIn):
    r = await role_of(body.employee_id)
    if not r["view_all"]:
        raise HTTPException(403, "Only HR / owner")
    return await swap_housekeeping()
