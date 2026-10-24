"""pt.414 — Duty Roster: store managers plan day-by-day duties (3–14 days) for their store, the Store Director
approves → published (app "My Duty" + WhatsApp). Changes to a published roster need a reason per staff and go
Store Director → HR / owner before they apply. Every applied change is kept per staff (owner's "changed how
often" view). Daily 8 pm WhatsApp reminder of tomorrow's duty."""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone, date
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from database import db
from helpers.branch_scope import normalize_branch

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
    doc = {"store_roles": roles, "hr_approvers": DEFAULT_HR, "off_blocked_days": ["fri", "sat", "sun"], "min_weekly_off": 1,
           "max_off_share": 0.34, "reminder_time_uae": "20:00", "reminder_enabled": True, "notify_whatsapp": True, "updated_at": _now()}
    await db[SETTINGS].update_one({"_id": "settings"}, {"$setOnInsert": doc}, upsert=True)
    return doc


async def _user(eid: str) -> dict:
    return await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "password": 0}) or {}


async def role_of(eid: str) -> dict:
    u = await _user(eid)
    if not u:
        raise HTTPException(404, "Unknown employee")
    s = await get_settings()
    role = (u.get("role") or "").lower()
    is_owner = eid in OWNER_IDS or role == "superadmin" or bool(u.get("is_admin"))
    is_hr = eid in (s.get("hr_approvers") or []) or role == "hr"
    makers = sorted(b for b, r in (s.get("store_roles") or {}).items() if eid in (r.get("makers") or []))
    # Portal Access → Duty Roster = planning authority for the user's portal branches (or own store)
    if "duty-roster" in [str(x) for x in (u.get("portal_access") or [])] and not is_owner:
        scope = [normalize_branch(b) for b in (u.get("portal_branches") or []) if b] or [normalize_branch(u.get("branch_id") or "")]
        makers = sorted(set(makers) | {b for b in scope if b and b != "HO"})
    approvers = sorted(b for b, r in (s.get("store_roles") or {}).items() if eid in (r.get("approvers") or []))
    return {"employee_id": eid, "name": u.get("name"), "branch": normalize_branch(u.get("branch_id") or ""), "is_owner": is_owner, "is_hr": is_hr,
            "maker_stores": makers, "approver_stores": approvers, "view_all": is_owner or is_hr,
            "can_plan": is_owner or bool(makers), "can_approve": is_owner or bool(approvers), "can_hr_approve": is_owner or is_hr, "settings": s}


def _can_view(r: dict, branch: str) -> bool:
    return r["view_all"] or branch in r["maker_stores"] or branch in r["approver_stores"]


def _can_plan(r: dict, branch: str) -> bool:
    return r["is_owner"] or branch in r["maker_stores"]


def _can_approve(r: dict, branch: str) -> bool:
    return r["is_owner"] or branch in r["approver_stores"]


async def _shifts() -> List[dict]:
    rows = await db.shifts.find({"is_active": {"$ne": False}}, {"_id": 0}).to_list(50)
    return rows


def _code_label(code: str, shifts: Dict[str, dict]) -> str:
    if code == OFF:
        return "Weekly off"
    if code == LEAVE:
        return "Leave"
    sh = shifts.get(code)
    if not sh:
        return code or "—"
    slots = " & ".join(f"{s.get('start')}–{s.get('end')}" for s in (sh.get("slots") or []))
    return f"{sh.get('name')} {slots}".strip()


async def _staff(branch: str) -> List[dict]:
    rows = await db.users.find({"is_active": {"$ne": False}, "branch_id": {"$regex": f"^{branch}$", "$options": "i"}},
                               {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1}).to_list(200)
    rows.sort(key=lambda x: ((x.get("designation") or ""), x.get("name") or ""))
    return rows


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


async def validate(branch: str, days: List[str], entries: Dict[str, Dict[str, str]], settings: dict) -> dict:
    """errors block saving (weekly off on a blocked day); warnings are shown but allowed."""
    errors, warnings = [], []
    staff = await _staff(branch)
    names = {s["employee_id"]: s.get("name") or s["employee_id"] for s in staff}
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
    return {"errors": errors, "warnings": warnings, "leave_days": {k: sorted(v) for k, v in leave.items()}}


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


async def _notify(eid: str, title: str, body: str, kind: str, wa: bool = True) -> None:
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


class ActIn(BaseModel):
    employee_id: str
    reason: Optional[str] = ""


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


# ───────────────────────── endpoints ─────────────────────────
@router.get("/me")
async def me(employee_id: str = Query(...)):
    r = await role_of(employee_id)
    s = r.pop("settings")
    stores = sorted((s.get("store_roles") or {}).keys())
    if not stores:
        stores = sorted({normalize_branch(b) for b in await db.users.distinct("branch_id", {"is_active": {"$ne": False}}) if b and b != "HO"})
    r["stores"] = stores if r["view_all"] else sorted(set(r["maker_stores"]) | set(r["approver_stores"]))
    r["shifts"] = await _shifts()
    r["off_blocked_days"] = s.get("off_blocked_days")
    r["pending"] = await _pending_count(r)
    return r


async def _pending_count(r: dict) -> dict:
    q_r = {"status": "pending_director"}
    q_c: dict = {"status": {"$in": ["pending_director", "pending_hr"]}}
    if not r["is_owner"]:
        q_r["branch"] = {"$in": r["approver_stores"]}
        if r["is_hr"]:
            q_c = {"$or": [{"status": "pending_hr"}, {"status": "pending_director", "branch": {"$in": r["approver_stores"]}}]}
        else:
            q_c = {"status": "pending_director", "branch": {"$in": r["approver_stores"]}}
    return {"rosters": await db[ROSTERS].count_documents(q_r) if (r["is_owner"] or r["approver_stores"]) else 0,
            "changes": await db[CHANGES].count_documents(q_c) if (r["is_owner"] or r["is_hr"] or r["approver_stores"]) else 0}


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
            "approved_by", "approved_by_name", "approved_at", "published_at", "rejected_reason", "change_count", "notes", "updated_at")
    out = {k: doc.get(k) for k in keys}
    out["staff_count"] = len(doc.get("entries") or {})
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
    doc["staff"] = await _staff(doc["branch"])
    doc["shifts"] = await _shifts()
    doc["changes"] = await db[CHANGES].find({"roster_id": roster_id}, {"_id": 0}).sort("requested_at", -1).to_list(50)
    doc["can"] = {"plan": _can_plan(r, doc["branch"]) and doc["status"] in ("draft", "rejected"),
                  "submit": _can_plan(r, doc["branch"]) and doc["status"] in ("draft", "rejected"),
                  "approve": _can_approve(r, doc["branch"]) and doc["status"] == "pending_director",
                  "request_change": (_can_plan(r, doc["branch"]) or _can_approve(r, doc["branch"])) and doc["status"] == "published",
                  "approve_change_director": _can_approve(r, doc["branch"]), "approve_change_hr": r["can_hr_approve"]}
    return doc


@router.post("/rosters")
async def create_roster(body: RosterIn):
    r = await role_of(body.employee_id)
    b = normalize_branch(body.branch)
    if not _can_plan(r, b):
        raise HTTPException(403, "Only the store manager (roster maker) of this store can plan its duty roster")
    if not 1 <= body.days <= MAX_DAYS:
        raise HTTPException(400, f"Pick 1–{MAX_DAYS} days")
    try:
        start = _d(body.date_from)
    except Exception:
        raise HTTPException(400, "date_from must be YYYY-MM-DD")
    days = [(start + timedelta(days=i)).isoformat() for i in range(body.days)]
    clash = await db[ROSTERS].find_one({"branch": b, "status": {"$ne": "rejected"}, "date_from": {"$lte": days[-1]}, "date_to": {"$gte": days[0]}}, {"_id": 0, "roster_id": 1, "date_from": 1, "date_to": 1, "status": 1})
    if clash:
        raise HTTPException(409, f"{b} already has a roster {_nice(clash['date_from'])}–{_nice(clash['date_to'])} ({clash['status']}). Open it instead.")
    entries: Dict[str, Dict[str, str]] = {}
    if body.copy_from:
        src = await db[ROSTERS].find_one({"roster_id": body.copy_from, "branch": b}, {"_id": 0, "days": 1, "entries": 1})
        if src and src.get("days"):
            blocked = set(r["settings"].get("off_blocked_days") or [])
            for eid, row in (src.get("entries") or {}).items():
                entries[eid] = {}
                for i, d in enumerate(days):
                    sd = src["days"][i % len(src["days"])]
                    if row.get(sd) and not (row[sd] == OFF and DOW[_d(d).weekday()] in blocked):
                        entries[eid][d] = row[sd]
    for eid, row in (body.entries or {}).items():
        entries[eid] = {d: c for d, c in row.items() if d in days and c}
    staff_ids = {s["employee_id"] for s in await _staff(b)}
    entries = {eid: row for eid, row in entries.items() if eid in staff_ids}
    v = await validate(b, days, entries, r["settings"])
    if v.get("errors"):
        raise HTTPException(422, {"detail": "Fix the blocked items before saving", "validation": v})
    doc = {"roster_id": f"DR-{b.replace(' ', '')[:6]}-{days[0].replace('-', '')}-{uuid.uuid4().hex[:4].upper()}", "branch": b, "date_from": days[0], "date_to": days[-1], "days": days,
           "status": "draft", "version": 0, "entries": entries, "notes": body.notes or "", "created_by": body.employee_id, "created_by_name": r["name"],
           "created_at": _now(), "updated_at": _now(), "change_count": 0}
    await db[ROSTERS].insert_one(dict(doc))
    doc["validation"] = v
    return doc


@router.put("/rosters/{roster_id}")
async def save_roster(roster_id: str, body: EntriesIn, force: bool = Query(False)):
    r = await role_of(body.employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_plan(r, doc["branch"]):
        raise HTTPException(403, "Only the store manager can edit this roster")
    if doc["status"] not in ("draft", "rejected"):
        raise HTTPException(400, "This roster is " + doc["status"].replace("_", " ") + " — use Request change instead")
    staff_ids = {s["employee_id"] for s in await _staff(doc["branch"])}
    entries = {eid: {d: c for d, c in row.items() if d in doc["days"] and c} for eid, row in body.entries.items() if eid in staff_ids}
    v = await validate(doc["branch"], doc["days"], entries, r["settings"])
    if v["errors"]:
        raise HTTPException(422, {"detail": "Fix the blocked items before saving", "validation": v})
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
        raise HTTPException(403, "Only the store manager can submit this roster")
    if doc["status"] not in ("draft", "rejected"):
        raise HTTPException(400, "Already " + doc["status"].replace("_", " "))
    v = await validate(doc["branch"], doc["days"], doc.get("entries") or {}, r["settings"])
    if v["errors"]:
        raise HTTPException(422, {"detail": "Fix the blocked items before submitting", "validation": v})
    if not doc.get("entries"):
        raise HTTPException(400, "Nothing planned yet")
    await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": {"status": "pending_director", "submitted_at": _now(), "submitted_by": body.employee_id, "rejected_reason": None}})
    approvers = (r["settings"].get("store_roles") or {}).get(doc["branch"], {}).get("approvers") or []
    for a in approvers:
        await _notify(a, "Duty roster awaiting your approval", f"{doc['branch']} {_nice(doc['date_from'])}–{_nice(doc['date_to'])} by {r['name']} ({len(doc.get('entries') or {})} staff). Open Portal → Duty Roster.", "duty_roster_approval")
    return {"status": "pending_director", "notified": approvers}


@router.post("/rosters/{roster_id}/approve")
async def approve_roster(roster_id: str, body: ActIn):
    r = await role_of(body.employee_id)
    doc = await db[ROSTERS].find_one({"roster_id": roster_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Roster not found")
    if not _can_approve(r, doc["branch"]):
        raise HTTPException(403, "Only the Store Director of this store can approve")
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
        raise HTTPException(403, "Only the Store Director of this store can send it back")
    if doc["status"] != "pending_director":
        raise HTTPException(400, "Roster is " + doc["status"].replace("_", " "))
    if not (body.reason or "").strip():
        raise HTTPException(400, "Please say what should change")
    await db[ROSTERS].update_one({"roster_id": roster_id}, {"$set": {"status": "rejected", "rejected_reason": body.reason.strip(), "rejected_by": body.employee_id, "rejected_at": _now()}})
    await _notify(doc["created_by"], "Duty roster sent back", f"{doc['branch']} {_nice(doc['date_from'])}–{_nice(doc['date_to'])}: {body.reason.strip()} — {r['name']}", "duty_roster")
    return {"status": "rejected"}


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
    for it in body.items:
        if it.date not in doc["days"]:
            raise HTTPException(400, f"{it.date} is outside this roster")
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
    approvers = (s.get("store_roles") or {}).get(doc["branch"], {}).get("approvers") or []
    for a in approvers:
        if a != body.employee_id:
            await _notify(a, "Duty roster change needs your approval", f"{doc['branch']}: {len(items)} change(s) by {r['name']} — e.g. {items[0]['name']} {_nice(items[0]['date'])}: {items[0]['reason'][:60]}", "duty_roster_approval")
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
            raise HTTPException(403, "Only the Store Director of this store approves first")
        nxt = "pending_hr"
        trail = {"step": "director_approved", "by": body.employee_id, "name": r["name"], "at": now}
        await db[CHANGES].update_one({"change_id": change_id}, {"$set": {"status": nxt, "director_by": body.employee_id, "director_at": now}, "$push": {"trail": trail}})
        for h in (r["settings"].get("hr_approvers") or []):
            await _notify(h, "Duty roster change — HR approval", f"{ch['branch']}: {len(ch['items'])} change(s), approved by {r['name']}. e.g. {ch['items'][0]['name']} {_nice(ch['items'][0]['date'])}: {ch['items'][0]['reason'][:60]}", "duty_roster_approval")
        if r["is_owner"]:  # owner approving as director also counts as the HR step
            affected = await _apply_change(ch, body.employee_id, r["name"])
            await db[CHANGES].update_one({"change_id": change_id}, {"$set": {"status": "approved", "hr_by": body.employee_id, "hr_at": now, "applied_at": now}, "$push": {"trail": {"step": "hr_approved", "by": body.employee_id, "name": r["name"], "at": now}}})
            return {"status": "approved", "staff_notified": len(affected)}
        return {"status": nxt}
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


@router.get("/my-duty")
async def my_duty(employee_id: str = Query(...), date_from: Optional[str] = None, days: int = 14):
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
    return {"employee_id": employee_id, "name": u.get("name"), "branch": normalize_branch(u.get("branch_id") or ""), "from": span[0], "to": span[-1], "days": out, "has_roster": any(x["code"] for x in out)}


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
    for x in rows:
        p = per.setdefault(x["employee_id"], {"employee_id": x["employee_id"], "name": x.get("name"), "branch": x["branch"], "changes": 0, "last_at": x["at"], "reasons": []})
        p["changes"] += 1
        if len(p["reasons"]) < 5:
            p["reasons"].append(f"{_nice(x['date'])}: {x['from_code'] or '—'} → {x['to_code'] or '—'} ({x['reason']})")
    staff_rows = sorted(per.values(), key=lambda p: -p["changes"])
    return {"since": since, "staff": staff_rows, "items": rows[:300], "total": len(rows)}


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


async def _reminder_loop():
    logger.info("[duty-roster] reminder loop started")
    while True:
        try:
            s = await get_settings()
            if s.get("reminder_enabled", True):
                now = datetime.now(timezone.utc) + timedelta(hours=4)
                try:
                    hh, mm = [int(x) for x in (s.get("reminder_time_uae") or "20:00").split(":")]
                except Exception:  # noqa: BLE001
                    hh, mm = 20, 0
                if now.hour > hh or (now.hour == hh and now.minute >= mm):
                    await send_tomorrow_reminders()
        except Exception as e:  # noqa: BLE001
            logger.error("[duty-roster] reminder loop error: %s", e)
        await asyncio.sleep(60)


def start_duty_reminder_scheduler():
    asyncio.ensure_future(_reminder_loop())
