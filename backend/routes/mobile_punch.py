"""pt.432 — Mobile punch-in for ALL staff.

Settings (`attendance_mobile_settings`, key main) decide who may punch from the phone, where they must be, what happens when a store
has no GPS pin yet, whether a selfie is needed, and the two reminders (not punched in N min after shift start · still punched in
M min after shift end). The check-in endpoint in routes/attendance.py calls `may_punch` / `evaluate_geo` / `selfie_gate`.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from database import db
from helpers.branch_scope import normalize_branch

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/attendance", tags=["Mobile punch"])

COLL = "attendance_mobile_settings"
LOG = "attendance_punch_reminder_log"
UAE = timezone(timedelta(hours=4))
DEFAULTS = {
    "all_staff": True, "scope": "all", "geo_mode": "strict", "missing_pin": "allow_flag", "selfie_mode": "registered_only",
    "reminder_in_enabled": True, "reminder_in_minutes": 10, "reminder_out_enabled": True, "reminder_out_minutes": 15,
    "announced_at": None, "announced_count": 0, "enabled_at": None, "enabled_by": None,
}
GEO_LABEL = {"within_range": "At the store", "away_from_store": "Away from the store", "store_pin_missing": "Store GPS pin missing",
             "other_store": "At another store"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def get_settings() -> dict:
    doc = await db[COLL].find_one({"key": "main"}, {"_id": 0}) or {}
    return {**DEFAULTS, **{k: v for k, v in doc.items() if k != "key"}}


async def can_edit(employee_id: str) -> bool:
    u = await db.users.find_one({"employee_id": str(employee_id)}, {"_id": 0, "role": 1, "is_admin": 1}) or {}
    role = (u.get("role") or "").lower()
    if u.get("is_admin") or role in ("superadmin", "hr"):
        return True
    try:
        from routes.duty_roster import get_settings as _dr_settings, OWNER_IDS
        hr = set((await _dr_settings()).get("hr_approvers") or []) | OWNER_IDS
    except Exception:  # noqa: BLE001
        hr = {"007", "110"}
    return str(employee_id) in hr


def _bkey(name) -> str:
    """Match key for store names: canonical form without spaces/hyphens ("Meenabazar" ≡ "MEENA BAZAR", "Quoz" ≡ "AL QUOZ")."""
    return normalize_branch(name).replace(" ", "").replace("-", "")


def home_stores(user: dict) -> List[str]:
    stores = [normalize_branch(b) for b in (user.get("assigned_branches") or []) if b]
    if not stores:
        b = normalize_branch(user.get("branch_id") or user.get("branch") or "")
        stores = [b] if b else []
    return stores


async def may_punch(user: dict, s: Optional[dict] = None) -> tuple:
    """Everyone when `all_staff` is on (minus the per-person block and the HO-only scope), else the old per-person flag."""
    s = s or await get_settings()
    if user.get("is_active") is False:
        return False, "Your account is inactive."
    if s.get("all_staff"):
        if user.get("mobile_checkin_blocked"):
            return False, "Mobile punch-in is switched off for your account. Please use the BioTime machine at your branch."
        if s.get("scope") == "stores" and "HO" in home_stores(user):
            return False, "Head Office staff use the BioTime machine — mobile punch-in is for store staff."
        return True, ""
    if user.get("allow_mobile_checkin"):
        return True, ""
    return False, "Mobile check-in is not enabled for your account. Please use the BioTime punching machine at your branch."


def _dist(lat1, lon1, lat2, lon2) -> float:
    import math
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


async def evaluate_geo(user: dict, lat: float, lng: float, s: Optional[dict] = None) -> dict:
    """→ {ok, geo_status, branch, distance_m, radius_m, detail}. Nearest of the person's own store(s) first; any other pinned
    store inside its circle counts as `other_store`; outside everything → strict refuses, flag accepts as `away_from_store`;
    no pin for the person's store(s) → `missing_pin` rule."""
    s = s or await get_settings()
    pins = {_bkey(p.get("branch_name")): p async for p in db.branch_locations.find({}, {"_id": 0})}
    mine = home_stores(user)
    mine_keys = {_bkey(b) for b in mine}
    my_pins = [pins[k] for k in mine_keys if k in pins]
    if not my_pins:
        store = mine[0] if mine else "your store"
        for p in pins.values():  # standing inside some other pinned store still counts
            d = _dist(lat, lng, p["latitude"], p["longitude"])
            if d <= float(p.get("radius_meters") or 50):
                return {"ok": True, "geo_status": "other_store", "branch": normalize_branch(p.get("branch_name")), "distance_m": round(d, 1), "radius_m": float(p.get("radius_meters") or 50), "detail": ""}
        if s.get("missing_pin") == "block":
            return {"ok": False, "geo_status": "store_pin_missing", "branch": store, "distance_m": None, "radius_m": None,
                    "detail": f"{store} has no GPS pin yet — mobile punch-in opens once HR sets it in Branch Locations. Please use the machine today."}
        return {"ok": True, "geo_status": "store_pin_missing", "branch": store, "distance_m": None, "radius_m": None, "detail": ""}
    best, best_d = None, float("inf")
    for p in my_pins:
        d = _dist(lat, lng, p["latitude"], p["longitude"])
        if d < best_d:
            best, best_d = p, d
    radius = float(best.get("radius_meters") or 50)
    name = normalize_branch(best.get("branch_name"))
    if best_d <= radius:
        return {"ok": True, "geo_status": "within_range", "branch": name, "distance_m": round(best_d, 1), "radius_m": radius, "detail": ""}
    for okey, p in pins.items():
        if okey in mine_keys:
            continue
        d = _dist(lat, lng, p["latitude"], p["longitude"])
        if d <= float(p.get("radius_meters") or 50):
            return {"ok": True, "geo_status": "other_store", "branch": normalize_branch(p.get("branch_name")), "distance_m": round(d, 1), "radius_m": float(p.get("radius_meters") or 50), "detail": ""}
    if s.get("geo_mode") == "flag":
        return {"ok": True, "geo_status": "away_from_store", "branch": name, "distance_m": round(best_d, 1), "radius_m": radius, "detail": ""}
    return {"ok": False, "geo_status": "away_from_store", "branch": name, "distance_m": round(best_d, 1), "radius_m": radius,
            "detail": f"You are {round(best_d)} m away from {name}. Move within {int(radius)} m of the store to punch in."}


async def selfie_gate(employee_id: str, descriptor, s: Optional[dict] = None) -> Optional[str]:
    """`required` → an approved face registration AND a selfie on every punch; `registered_only` → selfie only when registered; `none` → never."""
    s = s or await get_settings()
    mode = s.get("selfie_mode") or "registered_only"
    if mode == "none":
        return None
    reg = await db.face_registrations.find_one({"employee_id": employee_id, "status": "approved"}, {"_id": 0, "employee_id": 1})
    if mode == "required":
        if not reg:
            return "A selfie is required for mobile punch-in — register your face first (Attendance → Register face) and wait for HR approval."
        if not descriptor:
            return "Please take the selfie to punch in."
    elif reg and not descriptor:
        return "Please take the selfie to punch in."
    return None


# ───────────────────────── API ─────────────────────────
class SettingsIn(BaseModel):
    employee_id: str
    all_staff: Optional[bool] = None
    scope: Optional[str] = None
    geo_mode: Optional[str] = None
    missing_pin: Optional[str] = None
    selfie_mode: Optional[str] = None
    reminder_in_enabled: Optional[bool] = None
    reminder_in_minutes: Optional[int] = None
    reminder_out_enabled: Optional[bool] = None
    reminder_out_minutes: Optional[int] = None


_ALLOWED = {"scope": {"all", "stores"}, "geo_mode": {"strict", "flag"}, "missing_pin": {"allow_flag", "block"}, "selfie_mode": {"registered_only", "required", "none"}}


async def readiness(s: dict) -> dict:
    pins = {_bkey(p.get("branch_name")) async for p in db.branch_locations.find({}, {"_id": 0, "branch_name": 1})}
    stores = {}  # match key → display name (folds "Meenabazar" / "MEENA BAZAR" duplicates in the branches list)
    async for b in db.branches.find({"is_active": {"$ne": False}}, {"_id": 0, "name": 1}):
        k = _bkey(b.get("name"))
        if k:
            stores.setdefault(k, normalize_branch(b.get("name")))
    staff_by_store = {}
    total = enabled = blocked = 0
    async for u in db.users.find({"is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "branch_id": 1, "branch": 1, "assigned_branches": 1, "allow_mobile_checkin": 1, "mobile_checkin_blocked": 1}):
        total += 1
        ok, _ = await may_punch(u, s)
        enabled += 1 if ok else 0
        blocked += 1 if u.get("mobile_checkin_blocked") else 0
        for b in home_stores(u) or ["—"]:
            staff_by_store[_bkey(b)] = staff_by_store.get(_bkey(b), 0) + 1
    without = sorted(({"store": name, "staff": staff_by_store.get(k, 0)} for k, name in stores.items() if k not in pins), key=lambda w: -w["staff"])
    return {"stores_total": len(stores), "stores_pinned": len([k for k in stores if k in pins]), "stores_without_pin": without,
            "staff_total": total, "staff_enabled": enabled, "staff_blocked": blocked, "face_registered": await db.face_registrations.count_documents({"status": "approved"})}


@router.get("/mobile-settings")
async def mobile_settings(employee_id: str = Query(...)):
    s = await get_settings()
    editor = await can_edit(employee_id)
    return {"settings": s, "can_edit": editor, "readiness": (await readiness(s)) if editor else None}


@router.put("/mobile-settings")
async def put_mobile_settings(body: SettingsIn):
    if not await can_edit(body.employee_id):
        raise HTTPException(403, "Only HR or the owner can change mobile punch-in rules")
    s = await get_settings()
    upd = {}
    for k, v in body.model_dump(exclude={"employee_id"}, exclude_none=True).items():
        if k in _ALLOWED and v not in _ALLOWED[k]:
            raise HTTPException(400, f"{k} must be one of {sorted(_ALLOWED[k])}")
        if k.endswith("_minutes"):
            v = max(0, min(int(v), 180))
        upd[k] = v
    if upd.get("all_staff") and not s.get("all_staff"):
        upd["enabled_at"], upd["enabled_by"] = _now_iso(), body.employee_id
    if upd:
        upd["updated_at"], upd["updated_by"] = _now_iso(), body.employee_id
        await db[COLL].update_one({"key": "main"}, {"$set": upd}, upsert=True)
    s = await get_settings()
    return {"settings": s, "can_edit": True, "readiness": await readiness(s)}


class PersonIn(BaseModel):
    employee_id: str
    target_employee_id: str
    blocked: bool


@router.post("/mobile-settings/person")
async def set_person(body: PersonIn):
    """Per-person exception while `all_staff` is on (blocked → back to the machine)."""
    if not await can_edit(body.employee_id):
        raise HTTPException(403, "Only HR or the owner can change this")
    r = await db.users.update_one({"employee_id": body.target_employee_id}, {"$set": {"mobile_checkin_blocked": bool(body.blocked)}})
    if not r.matched_count:
        raise HTTPException(404, "Employee not found")
    return {"employee_id": body.target_employee_id, "blocked": bool(body.blocked)}


ANNOUNCE = ("📱 Mobile punch-in is now LIVE. From today please punch in and out from your phone: open Nishka One → Attendance → "
            "Check In when you reach the store (keep GPS on{selfie}) and Check Out when you leave. The BioTime machine stays as a backup.")


class AnnounceIn(BaseModel):
    employee_id: str
    dry_run: bool = False


@router.post("/mobile-settings/announce")
async def announce(body: AnnounceIn):
    """One WhatsApp + bell message to every staff member who may now punch from the phone."""
    if not await can_edit(body.employee_id):
        raise HTTPException(403, "Only HR or the owner can send the announcement")
    s = await get_settings()
    if not s.get("all_staff"):
        raise HTTPException(400, "Switch mobile punch-in on for all staff first")
    text = ANNOUNCE.format(selfie=", take the selfie" if s.get("selfie_mode") == "required" else (", take the selfie if asked" if s.get("selfie_mode") == "registered_only" else ""))
    from routes.otp_auth import _choose_otp_mobile
    from routes.whatsapp_service import send_whatsapp_text
    from helpers.notifications import create_notification
    sent = skipped = 0
    recipients = []
    async for u in db.users.find({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"_id": 0, "password": 0}):
        ok, _ = await may_punch(u, s)
        if not ok:
            continue
        mob, _ch = _choose_otp_mobile(u)
        recipients.append({"employee_id": u.get("employee_id"), "name": u.get("name"), "whatsapp": bool(mob)})
        if body.dry_run:
            continue
        try:
            await create_notification("Mobile punch-in is live", text.replace("📱 ", ""), "attendance_mobile_live", recipient_employee_id=u.get("employee_id"), reference_type="attendance")
        except Exception:  # noqa: BLE001
            pass
        if mob:
            try:
                res = await send_whatsapp_text(mob, text, context={"employee_id": u.get("employee_id"), "kind": "attendance_announcement"})
                sent += 1 if (res or {}).get("success") else 0
            except Exception as e:  # noqa: BLE001
                logger.warning("[mobile-punch] announce to %s failed: %s", u.get("employee_id"), e)
        else:
            skipped += 1
    if not body.dry_run:
        await db[COLL].update_one({"key": "main"}, {"$set": {"announced_at": _now_iso(), "announced_count": sent, "announced_by": body.employee_id}}, upsert=True)
    return {"dry_run": body.dry_run, "recipients": len(recipients), "whatsapp_sent": sent, "no_phone": skipped, "text": text, "sample": recipients[:5]}


@router.get("/mobile-rules/{employee_id}")
async def mobile_rules(employee_id: str):
    """What the app shows above the Check In button: may this person punch, where, selfie or not."""
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "password": 0})
    if not u:
        raise HTTPException(404, "Employee not found")
    s = await get_settings()
    ok, reason = await may_punch(u, s)
    stores = home_stores(u)
    pins = {_bkey(p.get("branch_name")): p async for p in db.branch_locations.find({"branch_name": {"$exists": True}}, {"_id": 0})}
    pinned = [b for b in stores if _bkey(b) in pins]
    reg = await db.face_registrations.find_one({"employee_id": employee_id, "status": "approved"}, {"_id": 0, "employee_id": 1})
    mode = s.get("selfie_mode") or "registered_only"
    selfie = mode == "required" or (mode == "registered_only" and bool(reg))
    radius = min((float(pins[_bkey(b)].get("radius_meters") or 50) for b in pinned), default=None)
    if not ok:
        hint = reason
    elif pinned:
        hint = f"Punch in within {int(radius)} m of {' / '.join(pinned)}" + (" · selfie" if selfie else "") + (" · punches away from the store are flagged to your manager" if s.get("geo_mode") == "flag" else "")
    elif s.get("missing_pin") == "block":
        hint = f"{stores[0] if stores else 'Your store'} has no GPS pin yet — use the machine until HR sets it"
    else:
        hint = f"{stores[0] if stores else 'Your store'} has no GPS pin yet — your punch is recorded and marked for HR" + (" · selfie" if selfie else "")
    return {"enabled": ok, "reason": reason, "stores": stores, "pinned": pinned, "radius_m": radius, "geo_mode": s.get("geo_mode"), "missing_pin": s.get("missing_pin"),
            "selfie_required": selfie, "face_registered": bool(reg), "selfie_mode": mode, "hint": hint,
            "reminders": {"in": s.get("reminder_in_enabled"), "in_minutes": s.get("reminder_in_minutes"), "out": s.get("reminder_out_enabled"), "out_minutes": s.get("reminder_out_minutes")}}


# ───────────────────────── reminders (every minute, prod only) ─────────────────────────
def _hhmm(s: str) -> Optional[int]:
    try:
        h, m = [int(x) for x in str(s).split(":")]
        return h * 60 + m
    except Exception:  # noqa: BLE001
        return None


async def punch_reminders(now: Optional[datetime] = None, dry_run: bool = False) -> dict:
    """Not punched in `reminder_in_minutes` after the rostered shift start → WhatsApp + bell (once a day). Still punched in
    `reminder_out_minutes` after the shift end → check-out nudge (once a day). Only for staff who may punch from the phone."""
    from routes.duty_roster import ROSTERS, OFF, LEAVE, _shifts, _notify
    s = await get_settings()
    if not (s.get("reminder_in_enabled") or s.get("reminder_out_enabled")):
        return {"skipped": "disabled"}
    now = now or datetime.now(UAE)
    today = now.strftime("%Y-%m-%d")
    minute = now.hour * 60 + now.minute
    shifts = {sh["shift_id"]: sh for sh in await _shifts()}
    out = {"in": 0, "out": 0, "checked": 0}
    async for roster in db[ROSTERS].find({"status": "published", "date_from": {"$lte": today}, "date_to": {"$gte": today}}, {"_id": 0, "branch": 1, "entries": 1}):
        entries = roster.get("entries") or {}
        ids = list(entries.keys())
        if not ids:
            continue
        atts = {a["employee_id"]: a async for a in db.attendance.find({"date": today, "employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "check_in_time": 1, "check_out_time": 1})}
        users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "password": 0})}
        for eid, row in entries.items():
            code = row.get(today)
            if not code or code in (OFF, LEAVE):
                continue
            sh = shifts.get(code)
            if not sh or not sh.get("slots"):
                continue
            u = users.get(eid)
            if not u:
                continue
            ok, _ = await may_punch(u, s)
            if not ok:
                continue
            starts = [_hhmm(x.get("start")) for x in sh["slots"] if _hhmm(x.get("start")) is not None]
            ends = [_hhmm(x.get("end")) for x in sh["slots"] if _hhmm(x.get("end")) is not None]
            if not starts or not ends:
                continue
            start, end = min(starts), max(ends)
            att = atts.get(eid) or {}
            out["checked"] += 1
            if s.get("reminder_in_enabled") and not att.get("check_in_time") and minute >= start + int(s.get("reminder_in_minutes") or 10) and minute < end:
                key = f"in-{eid}-{today}"
                if not await db[LOG].find_one({"key": key}):
                    out["in"] += 1
                    if not dry_run:
                        await db[LOG].insert_one({"key": key, "employee_id": eid, "kind": "in", "at": _now_iso(), "branch": roster.get("branch")})
                        await _notify(eid, "Punch in reminder", f"Your {sh.get('name') or code} shift started at {sh['slots'][0].get('start')} and you have not punched in yet. Open Nishka One → Attendance → Check In.", "attendance_punch_in_reminder")
            if s.get("reminder_out_enabled") and att.get("check_in_time") and not att.get("check_out_time") and minute >= end + int(s.get("reminder_out_minutes") or 15):
                key = f"out-{eid}-{today}"
                if not await db[LOG].find_one({"key": key}):
                    out["out"] += 1
                    if not dry_run:
                        await db[LOG].insert_one({"key": key, "employee_id": eid, "kind": "out", "at": _now_iso(), "branch": roster.get("branch")})
                        await _notify(eid, "Punch out reminder", f"Your shift ended at {sh['slots'][-1].get('end')} and you are still punched in. Open Nishka One → Attendance → Check Out before you leave.", "attendance_punch_out_reminder")
    return out


class RunIn(BaseModel):
    employee_id: str
    dry_run: bool = True


@router.post("/mobile-settings/reminders/run-now")
async def reminders_run_now(body: RunIn):
    if not await can_edit(body.employee_id):
        raise HTTPException(403, "HR / owner only")
    return await punch_reminders(dry_run=body.dry_run)


async def _loop():
    logger.info("[mobile-punch] reminder loop started")
    while True:
        try:
            await punch_reminders()
        except Exception as e:  # noqa: BLE001
            logger.error("[mobile-punch] reminder loop error: %s", e)
        await asyncio.sleep(60)


def start_punch_reminder_scheduler():
    asyncio.ensure_future(_loop())
