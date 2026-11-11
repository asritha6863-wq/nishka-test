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
    "reminder_in_enabled": True, "reminder_in_minutes": 0, "reminder_out_enabled": True, "reminder_out_minutes": 15,
    "alert_late": True, "alert_geo": True,  # pt.433 — WhatsApp + bell to the store manager the moment a punch is late / away
    "announced_at": None, "announced_count": 0, "enabled_at": None, "enabled_by": None,
}
GEO_LABEL = {"within_range": "At the store", "away_from_store": "Away from the store", "store_pin_missing": "Store GPS pin missing",
             "other_store": "At another store", "pending_approval": "Other store — waiting for approval", "other_store_approved": "Other store — approved"}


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


def punch_places(user: dict) -> List[str]:
    """pt.502 — where this person may punch in: their own store + the stores HR ticked (users.punch_stores); nothing ticked →
    own store + assigned stores (as before)."""
    home = normalize_branch(user.get("branch_id") or user.get("branch") or "")
    extra = [normalize_branch(b) for b in (user.get("punch_stores") or []) if b]
    base = extra if user.get("punch_stores") else home_stores(user)
    return list(dict.fromkeys([b for b in [home, *base] if b]))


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
    mine = punch_places(user)
    mine_keys = {_bkey(b) for b in mine}
    my_pins = [pins[k] for k in mine_keys if k in pins]

    def _other_store() -> Optional[dict]:
        # pt.502 — inside a pinned store that is NOT one of their places: the punch is accepted and waits for their manager's OK
        for okey, p in pins.items():
            if okey in mine_keys:
                continue
            d = _dist(lat, lng, p["latitude"], p["longitude"])
            r = float(p.get("radius_meters") or 50)
            if d <= r:
                return {"ok": True, "geo_status": "pending_approval", "branch": normalize_branch(p.get("branch_name")), "distance_m": round(d, 1), "radius_m": r, "detail": ""}
        return None

    if not my_pins:
        store = mine[0] if mine else "your store"
        other = _other_store()
        if other:
            return other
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
    other = _other_store()
    if other:
        return other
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
    alert_late: Optional[bool] = None
    alert_geo: Optional[bool] = None


_ALLOWED = {"scope": {"all", "stores"}, "geo_mode": {"strict", "flag"}, "missing_pin": {"allow_flag", "block"}, "selfie_mode": {"registered_only", "required", "none"}}


async def readiness(s: dict) -> dict:
    pins = {_bkey(p.get("branch_name")) async for p in db.branch_locations.find({}, {"_id": 0, "branch_name": 1})}
    stores = {}  # match key → display name (folds "Meenabazar" / "MEENA BAZAR" duplicates in the branches list)
    from routes.branches import get_branches
    for b in await get_branches():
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


class PlacesIn(BaseModel):
    employee_id: str
    target_employee_id: str
    stores: List[str] = []


@router.post("/mobile-settings/punch-places")
async def set_punch_places(body: PlacesIn):
    """pt.502 — HR ticks the stores a person may punch in at (their own store always counts). Empty list → back to the default."""
    if not await can_edit(body.employee_id):
        raise HTTPException(403, "Only HR or the owner can change punch-in places")
    u = await db.users.find_one({"employee_id": body.target_employee_id}, {"_id": 0, "password": 0})
    if not u:
        raise HTTPException(404, "Employee not found")
    from routes.branches import get_branches
    known = {_bkey(b.get("name")): normalize_branch(b.get("name")) for b in await get_branches() if b.get("name")}
    known.setdefault("HO", "HO")
    picked = []
    for b in body.stores:
        k = _bkey(b)
        if k not in known:
            raise HTTPException(400, f"Unknown store: {b}")
        picked.append(known[k])
    picked = list(dict.fromkeys(picked))
    await db.users.update_one({"employee_id": body.target_employee_id}, {"$set": {"punch_stores": picked, "punch_stores_by": body.employee_id, "punch_stores_at": _now_iso()}})
    return {"employee_id": body.target_employee_id, "punch_stores": picked, "places": punch_places({**u, "punch_stores": picked})}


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
    stores = punch_places(u)
    pins = {_bkey(p.get("branch_name")): p async for p in db.branch_locations.find({"branch_name": {"$exists": True}}, {"_id": 0})}
    pinned = [b for b in stores if _bkey(b) in pins]
    reg = await db.face_registrations.find_one({"employee_id": employee_id, "status": "approved"}, {"_id": 0, "employee_id": 1})
    mode = s.get("selfie_mode") or "registered_only"
    selfie = mode == "required" or (mode == "registered_only" and bool(reg))
    radius = min((float(pins[_bkey(b)].get("radius_meters") or 50) for b in pinned), default=None)
    can_pin = await _can_pin_store(u, stores[0] if stores else "")  # pt.446 — store manager / director / HR / owner may pin from the shop
    if not ok:
        hint = reason
    elif pinned:
        hint = f"Punch in within {int(radius)} m of {' / '.join(pinned)}" + (" · selfie" if selfie else "") + (" · punches away from the store are flagged to your manager" if s.get("geo_mode") == "flag" else "")
        hint += " · at any other store your manager approves it on WhatsApp"
    elif s.get("missing_pin") == "block":
        hint = f"{stores[0] if stores else 'Your store'} has no GPS pin yet — use the machine until HR sets it"
    else:
        hint = f"{stores[0] if stores else 'Your store'} has no GPS pin yet — your punch is recorded and marked for HR" + (" · selfie" if selfie else "")
        if can_pin:
            hint += ". You can pin the store from inside the shop (below)."
    return {"enabled": ok, "reason": reason, "stores": stores, "pinned": pinned, "radius_m": radius, "geo_mode": s.get("geo_mode"), "missing_pin": s.get("missing_pin"),
            "can_pin_store": can_pin, "pin": (pins.get(_bkey(stores[0])) if stores and stores[0] and _bkey(stores[0]) in pins else None),
            "selfie_required": selfie, "face_registered": bool(reg), "selfie_mode": mode, "hint": hint,
            "reminders": {"in": s.get("reminder_in_enabled"), "in_minutes": s.get("reminder_in_minutes"), "out": s.get("reminder_out_enabled"), "out_minutes": s.get("reminder_out_minutes")}}


# ───────────────────────── reminders (every minute, prod only) ─────────────────────────
def _hhmm(s: str) -> Optional[int]:
    try:
        h, m = [int(x) for x in str(s).split(":")]
        return h * 60 + m
    except Exception:  # noqa: BLE001
        return None


async def _can_pin_store(u: dict, branch: str) -> bool:
    """pt.446 — who may drop / move a store's GPS pin from the phone: HR / admin / owner, the store's Branch-Management manager
    or director, or a duty-roster planner / approver of that store."""
    eid = str(u.get("employee_id") or "")
    if not eid or not branch or branch == "HO":
        return False
    if await can_edit(eid):
        return True
    try:
        from routes.duty_roster import role_of
        r = await role_of(eid)
        return branch in r["maker_stores"] or branch in r["approver_stores"]
    except Exception:  # noqa: BLE001
        return False


class PinHereIn(BaseModel):
    employee_id: str
    latitude: float
    longitude: float
    accuracy_m: Optional[float] = None
    radius_meters: Optional[float] = None
    branch: Optional[str] = None


@router.post("/branch-locations/pin-here")
async def pin_store_here(body: PinHereIn):
    """pt.446 — the store manager stands inside the shop and pins it: saves the store's GPS pin (default 100 m radius — malls
    blur GPS indoors). Refused when the phone's accuracy is worse than 60 m, so a bad fix can never become the pin."""
    u = await db.users.find_one({"employee_id": body.employee_id}, {"_id": 0, "password": 0})
    if not u:
        raise HTTPException(404, "Employee not found")
    stores = home_stores(u)
    branch = normalize_branch(body.branch) if body.branch else (stores[0] if stores else "")
    if not branch:
        raise HTTPException(400, "You are not assigned to a store")
    if not await _can_pin_store(u, branch):
        raise HTTPException(403, f"Only the {branch} manager / director, HR or the owner can pin the store")
    acc = float(body.accuracy_m) if body.accuracy_m is not None else None
    if acc is not None and acc > 60:
        raise HTTPException(400, f"Your phone's position is only accurate to ±{int(acc)} m. Stand at the shop entrance, wait for ±30 m or better, then save again.")
    if not (-90 <= body.latitude <= 90 and -180 <= body.longitude <= 180):
        raise HTTPException(400, "Bad coordinates")
    radius = max(20.0, min(float(body.radius_meters or 100), 500.0))
    now = _now_iso()
    await db.branch_locations.update_one(
        {"branch_name": branch},
        {"$set": {"branch_name": branch, "latitude": body.latitude, "longitude": body.longitude, "radius_meters": radius, "updated_at": now,
                  "updated_by": body.employee_id, "set_from": "phone", "accuracy_m": acc}},
        upsert=True,
    )
    try:
        from routes.duty_roster import _notify
        for hr in [x for x in (await _hr_ids()) if x != body.employee_id]:
            await _notify(hr, f"Store pin set · {branch}", f"{u.get('name') or body.employee_id} pinned {branch} from the shop (±{int(acc) if acc is not None else '?'} m, radius {int(radius)} m). Check it in Admin Portal → Store GPS pins.", "store_pin_set", wa=False)
    except Exception:  # noqa: BLE001
        pass
    return {"branch": branch, "latitude": body.latitude, "longitude": body.longitude, "radius_meters": radius, "accuracy_m": acc, "updated_at": now}


async def _hr_ids() -> List[str]:
    try:
        from routes.duty_roster import get_settings as _dr_settings, OWNER_IDS
        return sorted(set((await _dr_settings()).get("hr_approvers") or []) | OWNER_IDS)
    except Exception:  # noqa: BLE001
        return ["007", "110"]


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
            if s.get("reminder_in_enabled") and not att.get("check_in_time") and minute >= start + int(s.get("reminder_in_minutes") or 0) and minute < end:
                key = f"in-{eid}-{today}"
                if not await db[LOG].find_one({"key": key}):
                    out["in"] += 1
                    if not dry_run:
                        await db[LOG].insert_one({"key": key, "employee_id": eid, "kind": "in", "at": _now_iso(), "branch": roster.get("branch")})
                        _at = sh['slots'][0].get('start')
                        _msg = (f"Your {sh.get('name') or code} shift starts now ({_at}) — please punch in. Open Nishka One → Attendance → Punch In."
                                if not int(s.get("reminder_in_minutes") or 0) else
                                f"Your {sh.get('name') or code} shift started at {_at} and you have not punched in yet. Open Nishka One → Attendance → Check In.")
                        await _notify(eid, "Punch in reminder", _msg, "attendance_punch_in_reminder")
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


# ───────────────────────── pt.433 · late / away alerts to the store manager ─────────────────────────
async def _shift_for(eid: str, branch: str, day: str) -> Optional[dict]:
    """Published rostered shift of this person for the day → {code, start 'HH:MM', end, name} or None (OFF / LEAVE / no roster)."""
    from routes.duty_roster import _published_covering, _shifts, OFF, LEAVE
    for b in {branch, *(await _user_stores(eid))}:
        doc = await _published_covering(b, day) if b else None
        code = ((doc or {}).get("entries") or {}).get(eid, {}).get(day)
        if code and code not in (OFF, LEAVE):
            sh = next((s for s in await _shifts() if s.get("shift_id") == code), None)
            if sh and sh.get("slots"):
                starts = sorted(s.get("start") for s in sh["slots"] if s.get("start"))
                ends = sorted(s.get("end") for s in sh["slots"] if s.get("end"))
                return {"code": code, "start": starts[0], "end": ends[-1], "name": sh.get("name") or code}
    return None


async def _user_stores(eid: str) -> List[str]:
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "branch_id": 1, "branch": 1, "assigned_branches": 1}) or {}
    return home_stores(u)


async def store_managers(branch: str, exclude: str = "") -> List[str]:
    """Store managers for a punch alert: Duty-Roster makers (+ Portal Access holders) of the store, else branches.manager_id."""
    ids = set()
    try:
        from routes.duty_roster import get_settings as _dr_settings, _store_makers
        ids |= set(await _store_makers(branch, await _dr_settings()))
    except Exception as e:  # noqa: BLE001
        logger.warning("[punch-alert] makers lookup failed: %s", e)
    if not ids:
        b = await db.branches.find_one({"name": {"$regex": f"^{branch}$", "$options": "i"}}, {"_id": 0, "manager_id": 1})
        if b and b.get("manager_id"):
            ids.add(str(b["manager_id"]))
    return sorted(i for i in ids if i and i != exclude)


async def punch_alert(user: dict, att: dict, s: Optional[dict] = None) -> dict:
    """After a mobile punch: late vs the rostered shift start (any minute) and/or a flagged geofence outcome → one WhatsApp + bell
    to the store manager(s). Returns what was stored on the attendance row: {late_min, shift_start, alerts[], alerted[]}."""
    from routes.duty_roster import _notify
    s = s or await get_settings()
    eid = user.get("employee_id")
    branch = normalize_branch(att.get("geo_branch") or att.get("location") or "")
    ci = att.get("check_in_time")
    ci_uae = ci.astimezone(UAE) if isinstance(ci, datetime) and ci.tzinfo else (ci.replace(tzinfo=timezone.utc).astimezone(UAE) if isinstance(ci, datetime) else datetime.now(UAE))
    day = ci_uae.strftime("%Y-%m-%d")
    out = {"late_min": 0, "shift_start": None, "alerts": [], "alerted": []}
    sh = await _shift_for(eid, branch, day)
    if sh:
        out["shift_start"] = sh["start"]
        hh, mm = [int(x) for x in sh["start"].split(":")]
        late = int((ci_uae - ci_uae.replace(hour=hh, minute=mm, second=0, microsecond=0)).total_seconds() // 60)
        out["late_min"] = max(0, late)
    name = user.get("name") or eid
    when = ci_uae.strftime("%H:%M")
    lines = []
    if s.get("alert_late", True) and out["late_min"] > 0:
        out["alerts"].append("late")
        lines.append(f"⏰ {name} punched in at {when} for the {out['shift_start']} shift at {branch} (+{out['late_min']} min).")
    gs = att.get("geo_status")
    if s.get("alert_geo", True) and gs and gs not in ("within_range", "pending_approval"):  # pt.502 — the approver already got the one-tap link
        out["alerts"].append(gs)
        if gs == "away_from_store":
            lines.append(f"📍 {name} punched in at {when} {int(att.get('geo_distance_m') or 0)} m away from {branch}.")
        elif gs == "store_pin_missing":
            lines.append(f"📍 {name} punched in at {when} — {branch} has no GPS pin yet, so the location could not be checked.")
        elif gs == "other_store":
            lines.append(f"📍 {name} punched in at {when} at {branch}, not at their own store.")
    if att.get("face_match") is False:
        out["alerts"].append("face_mismatch")
        lines.append(f"🙍 {name}'s selfie at {when} did not match the registered face.")
    if not lines:
        return out
    mgrs = await store_managers(branch, exclude=eid)
    if user.get("is_test_account") and mgrs:  # pt.502 — a QA punch only ever alerts QA accounts
        mgrs = [u["employee_id"] async for u in db.users.find({"employee_id": {"$in": mgrs}, "is_test_account": True}, {"_id": 0, "employee_id": 1})]
    for mgr in mgrs:
        try:
            await _notify(mgr, "Punch alert", " ".join(lines) + " Open Attendance → Team to review.", "attendance_punch_alert")
            out["alerted"].append(mgr)
        except Exception as e:  # noqa: BLE001
            logger.warning("[punch-alert] notify %s failed: %s", mgr, e)
    return out


# ───────────────────────── pt.433 · HR punch review (selfie strip · approve / query) ─────────────────────────
def _thumb(data_url: str) -> Optional[str]:
    """Selfie data-URL → 160 px wide JPEG data-URL (the raw selfie is ~40 KB; the strip shows up to 150 of them)."""
    try:
        import base64
        import io
        from PIL import Image as _PIL
        raw = data_url.split(",", 1)[1] if "," in data_url else data_url
        im = _PIL.open(io.BytesIO(base64.b64decode(raw))).convert("RGB")
        w, h = im.size
        im = im.resize((160, max(1, int(h * 160 / w))))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=60)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:  # noqa: BLE001
        return None


def _flags(a: dict) -> List[str]:
    f = []
    if (a.get("late_min") or 0) > 0:
        f.append("late")
    gs = a.get("geo_status")
    if gs and gs != "within_range":
        f.append(gs)
    if a.get("face_match") is False:
        f.append("face_mismatch")
    if not a.get("selfie_image") and not a.get("selfie_thumb"):
        f.append("no_selfie")
    return f


def _hm_uae(v) -> Optional[str]:
    if not isinstance(v, datetime):
        return None
    return (v.replace(tzinfo=timezone.utc) if not v.tzinfo else v).astimezone(UAE).strftime("%H:%M")


@router.get("/punch-review")
async def punch_review(employee_id: str = Query(...), date: Optional[str] = None, branch: Optional[str] = None):
    """HR strip of the day's mobile punches: selfie thumbnail, time, store, flags, review state. Flagged + unreviewed first."""
    if not await can_edit(employee_id):
        raise HTTPException(403, "HR / owner only")
    day = date or datetime.now(UAE).strftime("%Y-%m-%d")
    q = {"date": day, "source": "mobile", "check_in_time": {"$ne": None}}
    if branch:
        q["$or"] = [{"geo_branch": normalize_branch(branch)}, {"location": normalize_branch(branch)}]
    rows, pending_thumbs = [], []
    async for a in db.attendance.find(q, {"_id": 0}):
        thumb = a.get("selfie_thumb")
        if not thumb and a.get("selfie_image"):
            thumb = _thumb(a["selfie_image"])
            if thumb:
                pending_thumbs.append((a.get("attendance_id"), thumb))
        rows.append({"attendance_id": a.get("attendance_id"), "employee_id": a.get("employee_id"), "branch": a.get("geo_branch") or a.get("location"),
                     "check_in": _hm_uae(a.get("check_in_time")), "check_out": _hm_uae(a.get("check_out_time")), "geo_status": a.get("geo_status"), "geo_label": GEO_LABEL.get(a.get("geo_status") or "", a.get("geo_status")),
                     "geo_distance_m": a.get("geo_distance_m"), "face_match": a.get("face_match"), "late_min": a.get("late_min") or 0, "shift_start": a.get("shift_start"),
                     "selfie_thumb": thumb, "flags": _flags(a), "review": a.get("review"), "alerted": a.get("manager_alerted") or [],
                     "punch_approval": a.get("punch_approval")})
    for aid, thumb in pending_thumbs:
        await db.attendance.update_one({"attendance_id": aid}, {"$set": {"selfie_thumb": thumb}})
    names = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": [r["employee_id"] for r in rows]}}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1})}
    for r in rows:
        u = names.get(r["employee_id"]) or {}
        r["name"], r["designation"] = u.get("name") or r["employee_id"], u.get("designation") or ""
    rows.sort(key=lambda r: (bool(r["review"]), not r["flags"], r["check_in"] or ""))
    stores = sorted({r["branch"] for r in rows if r["branch"]})
    return {"date": day, "rows": rows, "stores": stores,
            "summary": {"punches": len(rows), "flagged": sum(1 for r in rows if r["flags"]), "to_review": sum(1 for r in rows if r["flags"] and not r["review"]),
                        "approved": sum(1 for r in rows if (r["review"] or {}).get("status") == "approved"), "queried": sum(1 for r in rows if (r["review"] or {}).get("status") == "queried")}}


class ReviewIn(BaseModel):
    employee_id: str
    action: str  # approve | query | clear
    note: Optional[str] = None


@router.post("/punch-review/{attendance_id}")
async def punch_review_action(attendance_id: str, body: ReviewIn):
    if not await can_edit(body.employee_id):
        raise HTTPException(403, "HR / owner only")
    if body.action not in ("approve", "query", "clear"):
        raise HTTPException(400, "action must be approve, query or clear")
    a = await db.attendance.find_one({"attendance_id": attendance_id}, {"_id": 0, "employee_id": 1, "date": 1, "check_in_time": 1, "geo_branch": 1})
    if not a:
        raise HTTPException(404, "Punch not found")
    if body.action == "clear":
        await db.attendance.update_one({"attendance_id": attendance_id}, {"$unset": {"review": ""}})
        return {"attendance_id": attendance_id, "review": None}
    hr = await db.users.find_one({"employee_id": body.employee_id}, {"_id": 0, "name": 1}) or {}
    review = {"status": "approved" if body.action == "approve" else "queried", "by": body.employee_id, "by_name": hr.get("name") or body.employee_id,
              "at": _now_iso(), "note": (body.note or "").strip()[:300]}
    await db.attendance.update_one({"attendance_id": attendance_id}, {"$set": {"review": review}})
    if body.action == "query":
        from routes.duty_roster import _notify
        ci = a.get("check_in_time")
        when = ((ci.replace(tzinfo=timezone.utc) if not ci.tzinfo else ci).astimezone(UAE).strftime("%H:%M")) if isinstance(ci, datetime) else ""
        n = (review["note"] or "").strip()
        note = f" HR says: {n}{'' if n[-1] in '.!?' else '.'}" if n else ""
        try:
            await _notify(a["employee_id"], "Question about your punch", f"HR has a question about your punch-in at {when} on {a.get('date')} ({a.get('geo_branch') or 'store'}).{note} Please reply to HR ({review['by_name']}).", "attendance_punch_query")
        except Exception as e:  # noqa: BLE001
            logger.warning("[punch-review] query notify failed: %s", e)
    return {"attendance_id": attendance_id, "review": review}
