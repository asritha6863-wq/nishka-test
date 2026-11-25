"""pt.353 — Travel Requests (Phase 1): one request per trip (individual or group) carrying every traveler's passport
block, the trip / flight / hotel / other needs, line-manager → Operations Head approvals, the travel-desk hand-over,
option selection (with re-approval over the limit), booking + documents, and the bill to Accounts.
Offices: UAE + India · currencies AED / INR / USD (AED is the reporting currency, rates in Settings)."""
import logging
import re
import uuid
from datetime import datetime, timezone, date, timedelta
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.session_auth import current_actor, actor_rank
from helpers.permissions import can_download
from helpers.org import ACTIVE_FILTER, get_department_head
from helpers import pii

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/travel", tags=["Travel"])

REQ, PROFILES, FILES, AUDIT, SETTINGS_COLL, COUNTERS = "travel_requests", "travel_profiles", "travel_files", "travel_audit", "travel_settings", "travel_counters"

CURRENCIES = ("AED", "INR", "USD")
CURRENCY_LABEL = {"AED": "UAE Dirham", "INR": "Indian Rupee", "USD": "US Dollar"}
COUNTRY_CURRENCY = {"UAE": "AED", "India": "INR"}
REASONS = {"client_meeting": "Client meeting", "site_visit": "Site visit", "purchase": "Purchase", "audit": "Audit", "training": "Training", "conference": "Conference",
           "internal_meeting": "Internal meeting", "other": "Other"}
TRIP_TYPES = {"one_way": "One-way", "return": "Return", "multi_city": "Multi-city"}
TRAVEL_MODES = {"air": "Air travel", "ground": "Local / ground travel", "hotel": "Hotel booking"}
GROUND_MODES = {"taxi": "Taxi", "company_car": "Company car", "rental": "Rental car", "train": "Train", "bus": "Bus / metro", "other": "Other"}
CABINS = {"economy": "Economy", "premium_economy": "Premium economy", "business": "Business", "first": "First"}
CABIN_RANK = {"economy": 0, "premium_economy": 1, "business": 2, "first": 3}
STATUSES = {
    "draft": "Draft", "pending_line_manager": "Pending line manager", "pending_operations_head": "Pending Operations Head",
    "sent_back": "Sent back", "rejected": "Rejected", "with_travel_desk": "With travel desk", "options_sent": "Options sent",
    "option_selected": "Option selected", "pending_reapproval": "Pending re-approval", "booked": "Booked, documents uploaded",
    "bill_submitted": "Bill submitted", "paid": "Paid, trip closed", "cancelled": "Cancelled",
    "approved": "Approved — travel & claim fares",
    # pt.509 — hotel booking: the desk e-mails the hotel → hotel confirms → Accounts pay → hotel's booking confirmation closes it
    "hotel_requested": "Booking request sent to the hotel", "hotel_confirmed": "Hotel confirmed — Accounts to pay", "payment_sent": "Paid — waiting for the hotel's booking confirmation",
}
NEXT_BY = {"draft": "Requester", "pending_line_manager": "Line approvers (manager → store director / HOD)", "pending_operations_head": "Operations Head", "sent_back": "Requester",
           "rejected": "—", "with_travel_desk": "Travel Desk", "options_sent": "Requester", "option_selected": "Travel Desk",
           "pending_reapproval": "Operations Head", "booked": "Travel Desk (submit bill)", "bill_submitted": "Accounts", "paid": "—",
           "cancelled": "Travel Desk (refund / penalty)", "approved": "Traveler (claim the fares with receipts after the trip)",
           "hotel_requested": "Hotel (reply to the booking e-mail) · Travel desk", "hotel_confirmed": "Accounts (pay the hotel)", "payment_sent": "Hotel (booking confirmation) · Travel desk"}
APPROVAL_STAGES = ("pending_line_manager", "pending_operations_head", "pending_reapproval")
DESK_ACTIVE = ("with_travel_desk", "options_sent", "option_selected", "pending_reapproval", "booked", "hotel_requested", "hotel_confirmed", "payment_sent")
LIVE = APPROVAL_STAGES + DESK_ACTIVE + ("bill_submitted", "approved")
EDITABLE = ("draft", "sent_back")
PII_FIELDS = ("passport_number", "visa_number", "emirates_id", "aadhaar", "pan")
PROFILE_KEYS = ("first_name", "middle_name", "last_name", "gender", "dob", "nationality", "passport_number", "passport_issue", "passport_expiry",
                "passport_place", "visa_required", "visa_type", "visa_number", "visa_expiry", "emirates_id", "aadhaar", "pan", "mobile", "email",
                "ffn", "meal_pref", "seat_pref", "emergency_name", "emergency_relation", "emergency_phone")
MANDATORY = ("first_name", "last_name", "gender", "dob", "nationality", "passport_number", "passport_expiry")

DEFAULT_SETTINGS = {
    "operations_head_ids": ["007"], "travel_desk_ids": ["187"], "accounts_ids": ["081", "192", "111", "140"], "finance_head_ids": ["107"],
    "settings_access_ids": [],   # pt.601 — besides admins + the Operations Head, only these people open Travel settings (admins add them)
    "reapproval_limits": {"AED": 5000.0, "INR": 100000.0, "USD": 1500.0},
    "fx_per_aed": {"INR": 26.0, "USD": round(1 / 3.67, 6)},
    "option_mode": "three", "quote_validity_days": 3, "sla_approver_hours": 24, "sla_desk_hours": 48,
    "passport_warn_months": 6, "min_advance_days": 3, "passport_nudge_repeat_days": 7, "passport_nudge_enabled": True, "policy_rules": [],
    "digest_enabled": True, "digest_recipient_ids": ["107", "007"], "digest_day": 1, "digest_hour_uae": 9, "emergency_contact": "",
    "class_by_grade": {"A": "business", "B": "business", "C": "economy", "D": "economy", "E": "economy"},
    "hotel_cap_per_night": {"AED": 600.0, "INR": 8000.0, "USD": 160.0},
    "per_diem_daily": {"AED": 150.0, "INR": 2000.0, "USD": 50.0},
    "desk_contact": "", "vendors": [], "delegates": [], "notify_whatsapp": True, "notify_email": True,
    "desk_auto_assign": True,   # pt.369 — new desk trips go to the member with the lightest load
    "ocr_monthly_cap": 0,       # pt.371 — receipts the vision model may read per month (0 = no cap); alerts at 80 % and 100 %
    "desk_links": [],           # pt.372 — extra quick-search links for the desk [{name, url (placeholders), kind flight|hotel|other}]
    "desk_links_enabled": [],   # pt.373 — keys of the portal-catalog entries switched on in Settings
    "fare_watch_pct": 25,       # pt.373 — flag a typed fare more than N % above what we paid last time on the route & cabin (0 = off)
    "portal_catalog": None,     # pt.375 — agency / airline portals the admin can switch on; None → PORTAL_DEFAULTS (admins add their own in Settings)
    "quick_confirm_enabled": True,   # pt.376 — single-quote recommendations carry a one-tap confirm link (WhatsApp / e-mail) for the requester
    "hotel_accounts_email": "",      # pt.509 — Accounts mailbox copied on hotel booking / payment mails (blank → the Accounts team's own e-mails)
    "checkin_reminder_enabled": True,   # pt.511 — WhatsApp to the guests the day before check-in
    "checkin_reminder_hour": 10,        # UAE hour
    "checkout_reminder_enabled": True,  # pt.512 — check-out morning WhatsApp + 1-tap rating link
    "checkout_reminder_hour": 9,        # UAE hour
    "hotel_reply_alert_ids": ["165", "187"],   # pt.513 — WhatsApp the moment a hotel's rate / booking reply arrives (+ the trip's desk handler)
    "reply_nudge_enabled": True,        # pt.514 — hotel / agency silent for N office hours → WhatsApp the desk + polite reminder e-mail
    "reply_nudge_hours": 3,             # office hours (09:00–19:00 UAE)
}
PORTAL_DEFAULTS = [   # pt.373/375 — seed of the portal catalog (settings.portal_catalog); edited from Travel → Settings → Desk quick links
    {"key": "tbo", "name": "TBO Holidays", "kind": "other", "url": "https://www.tbo.com/"},
    {"key": "ratehawk", "name": "RateHawk", "kind": "hotel", "url": "https://www.ratehawk.com/"},
    {"key": "cleartrip", "name": "Cleartrip for Business", "kind": "other", "url": "https://www.cleartrip.ae/"},
    {"key": "musafir", "name": "Musafir", "kind": "other", "url": "https://www.musafir.com/"},
    {"key": "alrais", "name": "Al Rais Travel", "kind": "other", "url": "https://www.alrais.com/"},
    {"key": "dnata", "name": "Dnata Travel", "kind": "other", "url": "https://www.dnatatravel.com/"},
    {"key": "emirates", "name": "Emirates", "kind": "flight", "url": "https://www.emirates.com/ae/english/"},
    {"key": "flydubai", "name": "flydubai", "kind": "flight", "url": "https://www.flydubai.com/en/"},
    {"key": "airindia", "name": "Air India", "kind": "flight", "url": "https://www.airindia.com/"},
    {"key": "indigo", "name": "IndiGo", "kind": "flight", "url": "https://www.goindigo.in/"},
    {"key": "airarabia", "name": "Air Arabia", "kind": "flight", "url": "https://www.airarabia.com/en"},
]


def portal_catalog(s: dict) -> list:
    cat = s.get("portal_catalog")
    return [dict(x) for x in (cat if isinstance(cat, list) else PORTAL_DEFAULTS)]


# ─────────────────────────────── small helpers ───────────────────────────────
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _r2(x) -> float:
    try:
        return round(float(x or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def _who(u: dict) -> dict:
    return {"employee_id": str(u.get("employee_id") or ""), "name": u.get("name") or str(u.get("employee_id") or "")}


def _hist(actor: Optional[dict], action: str, note: str = "") -> dict:
    return {"at": _now(), "by": _who(actor or {"employee_id": "system", "name": "System"}), "action": action, "note": note or ""}


async def _auto_balance(doc: dict, s: dict):
    """pt.369 — a trip that just reached the desk goes to the member with the lightest load
    (fewest active trips → fewest urgent → Settings order) unless someone already holds it. Settings toggle `desk_auto_assign`."""
    if doc.get("desk_handler") or not s.get("desk_auto_assign", True):
        return
    ids = [str(x) for x in s.get("travel_desk_ids") or []]
    if not ids:
        return
    load = {i: [0, 0] for i in ids}
    async for r in db[REQ].find({"status": {"$in": list(DESK_ACTIVE)}, "desk_handler.employee_id": {"$in": ids}, "trip_id": {"$ne": doc.get("trip_id")}},
                                {"_id": 0, "desk_handler.employee_id": 1, "urgent": 1}):
        e = r["desk_handler"]["employee_id"]
        load[e][0] += 1
        load[e][1] += 1 if r.get("urgent") else 0
    pick = min(ids, key=lambda i: (load[i][0], load[i][1], ids.index(i)))
    p = (await _people([pick]) or [{}])[0]
    name = p.get("name") or pick
    doc["desk_handler"] = {"employee_id": pick, "name": name, "at": _now(), "by": {"employee_id": "system", "name": "Auto-balance"}, "auto": True}
    doc["history"].append(_hist(None, "desk_assigned", f"{name} · auto-balanced (lightest load · {load[pick][0]} active)"))
    from routes import travel_notify as tn
    tn.kick(tn.dispatch(kind="desk_assigned", doc=doc, people_rows=await tn.people([pick]), head=f"🧳 New trip in your queue · {doc['number']}",
                        lead="Assigned to you automatically (lightest load). Work it from the desk queue — or hand it to a colleague.",
                        link=tn.app_link(doc["trip_id"]), s=s, notif_type="travel_desk_assigned", inapp_only=True))
    from routes.travel_desk import check_desk_load
    await check_desk_load(s)


def _parse_date(v) -> Optional[str]:
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s[:10], fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _d(iso: Optional[str]) -> Optional[date]:
    try:
        return date.fromisoformat(iso[:10]) if iso else None
    except ValueError:
        return None


def ddmmyyyy(iso: Optional[str]) -> str:
    dd = _d(iso)
    return dd.strftime("%d/%m/%Y") if dd else ""


def _norm_cur(c) -> str:
    c = str(c or "AED").upper()
    return c if c in CURRENCIES else "AED"


def to_aed(amount, cur: str, s: dict) -> float:
    cur = _norm_cur(cur)
    if cur == "AED":
        return _r2(amount)
    rate = float((s.get("fx_per_aed") or {}).get(cur) or 0)
    return _r2(float(amount or 0) / rate) if rate else 0.0


def fx_rate_text(cur: str, s: dict) -> str:
    cur = _norm_cur(cur)
    if cur == "AED":
        return "1 AED = 1 AED"
    rate = float((s.get("fx_per_aed") or {}).get(cur) or 0)
    if cur == "USD" and rate:
        return f"1 USD = {1 / rate:,.2f} AED"
    return f"1 AED = {rate:,.2f} {cur}"


async def get_settings() -> dict:
    doc = await db[SETTINGS_COLL].find_one({"key": "main"}, {"_id": 0}) or {}
    s = {**DEFAULT_SETTINGS, **{k: v for k, v in doc.items() if v is not None}}
    for k in ("reapproval_limits", "fx_per_aed", "class_by_grade", "hotel_cap_per_night", "per_diem_daily"):
        s[k] = {**DEFAULT_SETTINGS[k], **(doc.get(k) or {})}
    for k in ("operations_head_ids", "travel_desk_ids", "accounts_ids", "finance_head_ids"):
        s[k] = [str(x) for x in (s.get(k) or [])]
    return s


async def next_number(prefix: str = "TR") -> str:
    year = datetime.now(timezone.utc).year
    doc = await db[COUNTERS].find_one_and_update({"key": f"{prefix}-{year}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
    return f"{prefix}-{year}-{int(doc['seq']):04d}"


async def audit(actor: Optional[dict], action: str, trip: dict, note: str = "", extra: Optional[dict] = None):
    await db[AUDIT].insert_one({"audit_id": str(uuid.uuid4()), "at": _now(), "by": _who(actor or {"employee_id": "system", "name": "System"}), "action": action,
                                "trip_id": trip.get("trip_id"), "number": trip.get("number"), "note": note or "", **(extra or {})})


def _caps(u: dict, s: dict) -> dict:
    eid = str(u.get("employee_id") or "")
    role = (u.get("role") or "employee").lower()
    admin = actor_rank(u) >= 1000 or role == "superadmin" or u.get("is_admin") is True
    ops = eid in s["operations_head_ids"]
    desk = eid in s["travel_desk_ids"]
    fin = eid in s["finance_head_ids"]
    acc = eid in s["accounts_ids"] or fin
    return {"admin": admin, "ops_head": ops, "desk": desk, "accounts": acc, "finance_head": fin,
            "manage": admin or ops or desk, "view_all": admin or ops or desk or acc, "pii": admin or ops or desk,
            "settings": admin or ops or eid in (s.get("settings_access_ids") or [])}


async def _ctx(request: Request):
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    full = await db.users.find_one({"employee_id": str(actor.get("employee_id"))},
                                   {"_id": 0, "name": 1, "role": 1, "is_admin": 1, "department": 1, "branch_id": 1, "designation": 1, "grade": 1, "country": 1}) or {}
    actor = {**full, **{k: v for k, v in actor.items() if v is not None}}
    s = await get_settings()
    return actor, s, _caps(actor, s)


async def _user(eid: str) -> dict:
    u = await db.users.find_one({"employee_id": str(eid), **ACTIVE_FILTER}, {"_id": 0, "password": 0})
    if not u:
        raise HTTPException(status_code=404, detail=f"Employee {eid} not found or inactive")
    return u


def _country_of(u: dict) -> str:
    c = str(u.get("country") or "").strip().lower()
    if c in ("india", "in", "ind"):
        return "India"
    mob = str(u.get("official_mobile") or u.get("mobile_number") or "")
    return "India" if mob.startswith("+91") else "UAE"


def _delegate_ok(actor_id: str, approver_ids: list, s: dict) -> bool:
    today = date.today().isoformat()
    for d in s.get("delegates") or []:
        if str(d.get("to")) == actor_id and str(d.get("for")) in approver_ids and (not d.get("until") or str(d.get("until")) >= today):
            return True
    return False


def _can_act_for(actor: dict, caps: dict, approver_ids: list, s: dict) -> bool:
    eid = str(actor.get("employee_id") or "")
    return caps["admin"] or eid in approver_ids or _delegate_ok(eid, [str(a) for a in approver_ids], s)


# ─────────────────────────────── profiles (passport block) ───────────────────────────────
def _from_master(u: dict) -> dict:
    name = str(u.get("name") or "").strip()
    parts = name.split()
    first = u.get("first_name") or (parts[0] if parts else "")
    last = u.get("last_name") or (parts[-1] if len(parts) > 1 else "")
    middle = u.get("middle_name") or (" ".join(parts[1:-1]) if len(parts) > 2 else "")
    return {"first_name": first, "middle_name": middle, "last_name": last, "gender": (u.get("gender") or "").title() or "",
            "dob": _parse_date(u.get("date_of_birth")), "nationality": u.get("nationality") or "",
            "passport_number": u.get("passport_number") or "", "passport_issue": _parse_date(u.get("passport_issue_date")),
            "passport_expiry": _parse_date(u.get("passport_expiry")), "passport_place": u.get("passport_issue_country") or "",
            "visa_required": False, "visa_type": u.get("visa_type") or "", "visa_number": u.get("visa_number") or "", "visa_expiry": _parse_date(u.get("visa_expiry")),
            "emirates_id": u.get("emirates_id") or "", "aadhaar": "", "pan": "",
            "mobile": u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile") or "", "email": u.get("work_email") or u.get("email") or u.get("personal_email") or "",
            "ffn": "", "meal_pref": "", "seat_pref": "",
            "emergency_name": u.get("emergency_contact_name") or "", "emergency_relation": u.get("emergency_contact_relationship") or "", "emergency_phone": u.get("emergency_contact_number") or ""}


def _enc_profile(p: dict) -> dict:
    out = {}
    for k in PROFILE_KEYS:
        v = p.get(k)
        if k in PII_FIELDS:
            out[k + "_enc"] = pii.encrypt(v) if v and not str(v).startswith(pii.PREFIX) else (v or None)
        elif k in ("dob", "passport_issue", "passport_expiry", "visa_expiry"):
            out[k] = _parse_date(v)
        elif k == "visa_required":
            out[k] = bool(v)
        else:
            out[k] = str(v or "").strip()
    for k in ("passport_file_id", "visa_file_id", "id_file_id"):
        if p.get(k):
            out[k] = p[k]
    return out


def _dec_profile(p: dict) -> dict:
    out = {k: p.get(k) for k in PROFILE_KEYS if k not in PII_FIELDS}
    for k in PII_FIELDS:
        out[k] = pii.decrypt(p.get(k + "_enc")) or ""
    for k in ("passport_file_id", "visa_file_id", "id_file_id"):
        out[k] = p.get(k)
    return out


def _pub_profile(p: dict, reveal: bool) -> dict:
    full = _dec_profile(p or {})
    if reveal:
        return {**full, "masked": False}
    for k in PII_FIELDS:
        full[k] = pii.mask(full[k]) if full[k] else ""
    full["dob"] = None
    return {**full, "masked": True}


def _missing(p: dict) -> list:
    d = _dec_profile(p) if any(k.endswith("_enc") for k in p) else p
    return [k for k in MANDATORY if not d.get(k)]


def _passport_warning(p: dict, depart: Optional[str], s: dict) -> Optional[str]:
    exp, dep = _d(p.get("passport_expiry")), _d(depart)
    if not exp:
        return None
    if dep and exp <= dep:
        return f"Passport expires {exp.strftime('%d/%m/%Y')} — before or on the travel date"
    months = int(s.get("passport_warn_months") or 6)
    if dep and exp < dep + timedelta(days=30 * months):
        return f"Passport expires {exp.strftime('%d/%m/%Y')} — within {months} months of travel"
    return None


async def _load_profile(eid: str) -> tuple:
    """(profile dict with *_enc fields, source) — saved traveler profile, else the employee master."""
    doc = await db[PROFILES].find_one({"employee_id": str(eid)}, {"_id": 0})
    if doc and doc.get("profile"):
        return doc["profile"], "profile"
    u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "password": 0})
    return (_enc_profile(_from_master(u)) if u else _enc_profile({})), ("employee_master" if u else "empty")


async def _save_profile(eid: str, enc: dict, actor: dict):
    await db[PROFILES].update_one({"employee_id": str(eid)}, {"$set": {"employee_id": str(eid), "profile": enc, "updated_at": _now(), "updated_by": _who(actor)}}, upsert=True)
    await _sync_profile_to_open_trips(str(eid), enc, actor)


SYNC_STAGES = APPROVAL_STAGES + ("with_travel_desk", "options_sent", "option_selected")


async def _sync_profile_to_open_trips(eid: str, enc: dict, actor: dict) -> int:
    """pt.354 — a renewed passport / visa on the profile flows into the traveler's open (not yet booked) requests, so expiry nudges clear."""
    n = 0
    async for doc in db[REQ].find({"status": {"$in": list(SYNC_STAGES)}, "travelers": {"$elemMatch": {"employee_id": eid, "status": {"$ne": "removed"}}}}, {"_id": 0, "trip_id": 1, "travelers": 1, "depart_date": 1}):
        s = await get_settings()
        lines = doc.get("travelers") or []
        for t in lines:
            if t.get("employee_id") == eid and t.get("status") != "removed":
                t["profile"] = enc
                t["missing"] = _missing(enc)
                t["passport_warning"] = _passport_warning(_dec_profile(enc), doc.get("depart_date"), s)
        await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": {"travelers": lines}, "$push": {"history": _hist(actor, "profile_synced", f"passport details updated from the profile of {eid}")}})
        n += 1
    return n


def _merge_profile(base_enc: dict, incoming: dict) -> dict:
    """Incoming non-blank values win; blanks keep what the profile already had."""
    base = _dec_profile(base_enc or {})
    out = dict(base)
    for k in PROFILE_KEYS:
        v = incoming.get(k)
        if k == "visa_required":
            if v is not None:
                out[k] = bool(v)
        elif v not in (None, ""):
            out[k] = v
    for k in ("passport_file_id", "visa_file_id", "id_file_id"):
        if incoming.get(k):
            out[k] = incoming[k]
    return _enc_profile(out)


class ProfileIn(BaseModel):
    first_name: Optional[str] = None
    middle_name: Optional[str] = None
    last_name: Optional[str] = None
    gender: Optional[str] = None
    dob: Optional[str] = None
    nationality: Optional[str] = None
    passport_number: Optional[str] = None
    passport_issue: Optional[str] = None
    passport_expiry: Optional[str] = None
    passport_place: Optional[str] = None
    visa_required: Optional[bool] = None
    visa_type: Optional[str] = None
    visa_number: Optional[str] = None
    visa_expiry: Optional[str] = None
    emirates_id: Optional[str] = None
    aadhaar: Optional[str] = None
    pan: Optional[str] = None
    mobile: Optional[str] = None
    email: Optional[str] = None
    ffn: Optional[str] = None
    meal_pref: Optional[str] = None
    seat_pref: Optional[str] = None
    emergency_name: Optional[str] = None
    emergency_relation: Optional[str] = None
    emergency_phone: Optional[str] = None


async def _profile_payload(eid: str, reveal: bool) -> dict:
    u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1, "designation": 1, "grade": 1, "branch_id": 1, "country": 1, "official_mobile": 1, "mobile_number": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")
    enc, source = await _load_profile(eid)
    files = await db[FILES].find({"employee_id": str(eid), "trip_id": None, "deleted": {"$ne": True}}, {"_id": 0, "storage_path": 0}).to_list(20)
    return {"employee_id": u["employee_id"], "name": u.get("name"), "department": u.get("department"), "designation": u.get("designation"), "grade": u.get("grade"),
            "country": _country_of(u), "source": source, "profile": _pub_profile(enc, reveal), "missing": _missing(enc),
            "files": [{k: v for k, v in f.items()} for f in files] if reveal else []}


@router.get("/profile")
async def my_profile(request: Request):
    actor, s, caps = await _ctx(request)
    return await _profile_payload(str(actor["employee_id"]), True)


@router.get("/profile/{eid}")
async def profile_of(eid: str, request: Request):
    actor, s, caps = await _ctx(request)
    return await _profile_payload(eid, caps["pii"] or eid == str(actor["employee_id"]))


@router.put("/profile")
async def put_my_profile(body: ProfileIn, request: Request):
    actor, s, caps = await _ctx(request)
    eid = str(actor["employee_id"])
    enc, _src = await _load_profile(eid)
    merged = _merge_profile(enc, body.model_dump())
    await _save_profile(eid, merged, actor)
    return await _profile_payload(eid, True)


@router.put("/profile/{eid}")
async def put_profile_of(eid: str, body: ProfileIn, request: Request):
    actor, s, caps = await _ctx(request)
    if not (caps["pii"] or eid == str(actor["employee_id"])):
        raise HTTPException(status_code=403, detail="Only the traveler, the travel desk or admins can edit passport details")
    await _user(eid)
    enc, _src = await _load_profile(eid)
    merged = _merge_profile(enc, body.model_dump())
    await _save_profile(eid, merged, actor)
    return await _profile_payload(eid, True)


# ─────────────────────────────── settings ───────────────────────────────
class SettingsIn(BaseModel):
    settings_access_ids: Optional[List[str]] = None   # pt.601 — admins only
    operations_head_ids: Optional[List[str]] = None
    travel_desk_ids: Optional[List[str]] = None
    accounts_ids: Optional[List[str]] = None
    finance_head_ids: Optional[List[str]] = None
    reapproval_limits: Optional[dict] = None
    fx_per_aed: Optional[dict] = None
    option_mode: Optional[str] = None
    quote_validity_days: Optional[int] = None
    sla_approver_hours: Optional[int] = None
    sla_desk_hours: Optional[int] = None
    passport_warn_months: Optional[int] = None
    min_advance_days: Optional[int] = None
    passport_nudge_repeat_days: Optional[int] = None
    passport_nudge_enabled: Optional[bool] = None
    policy_rules: Optional[List[dict]] = None
    digest_enabled: Optional[bool] = None
    desk_auto_assign: Optional[bool] = None
    ocr_monthly_cap: Optional[int] = None
    desk_links: Optional[List[dict]] = None
    desk_links_enabled: Optional[List[str]] = None
    portal_catalog: Optional[List[dict]] = None
    fare_watch_pct: Optional[int] = None
    digest_recipient_ids: Optional[List[str]] = None
    digest_day: Optional[int] = None
    digest_hour_uae: Optional[int] = None
    emergency_contact: Optional[str] = None
    class_by_grade: Optional[dict] = None
    hotel_cap_per_night: Optional[dict] = None
    per_diem_daily: Optional[dict] = None
    desk_contact: Optional[str] = None
    vendors: Optional[List[dict]] = None
    delegates: Optional[List[dict]] = None
    notify_whatsapp: Optional[bool] = None
    notify_email: Optional[bool] = None
    quick_confirm_enabled: Optional[bool] = None
    hotel_accounts_email: Optional[str] = None
    checkin_reminder_enabled: Optional[bool] = None
    checkin_reminder_hour: Optional[int] = None
    checkout_reminder_enabled: Optional[bool] = None
    checkout_reminder_hour: Optional[int] = None
    hotel_reply_alert_ids: Optional[List[str]] = None
    reply_nudge_enabled: Optional[bool] = None
    reply_nudge_hours: Optional[int] = None


async def _people(ids: list) -> list:
    ids = [str(x) for x in ids or []]
    rows = await db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1}).to_list(50) if ids else []
    by = {r["employee_id"]: r for r in rows}
    return [by.get(i) or {"employee_id": i, "name": i} for i in ids]


def _settings_view(s: dict) -> dict:
    return {**s, "fx_text": {c: fx_rate_text(c, s) for c in CURRENCIES}, "currencies": [{"code": c, "label": CURRENCY_LABEL[c]} for c in CURRENCIES],
            "reasons": [{"key": k, "label": v} for k, v in REASONS.items()], "cabins": [{"key": k, "label": v} for k, v in CABINS.items()],
            "trip_types": [{"key": k, "label": v} for k, v in TRIP_TYPES.items()], "statuses": [{"key": k, "label": v} for k, v in STATUSES.items()],
            "ground_modes": [{"key": k, "label": v} for k, v in GROUND_MODES.items()]}


@router.get("/settings")
async def read_settings(request: Request):
    actor, s, caps = await _ctx(request)
    if not caps["settings"]:   # pt.601 — owner: Travel settings are for admins, the Operations Head and people an admin names
        raise HTTPException(status_code=403, detail="Travel settings are only for admins and the Operations Head — ask an admin to add you under Travel → Settings → Who can open Travel settings")
    from helpers import travel_policy
    out = _settings_view(s)
    out["people"] = {k: await _people(s[k]) for k in ("operations_head_ids", "travel_desk_ids", "accounts_ids", "finance_head_ids")}
    for k in ("digest_recipient_ids", "hotel_reply_alert_ids", "settings_access_ids"):
        out["people"][k] = await _people(s.get(k) or [])
    out["policy_rules_effective"] = travel_policy.rules_of(s)
    out["policy_actions"] = [{"key": k, "label": v} for k, v in travel_policy.ACTION_LABEL.items()]
    out["can_edit"] = bool(caps["settings"])
    out["can_grant"] = bool(caps["admin"])
    from routes.travel_desk_tools import inbound_info
    out["suggested_links"] = portal_catalog(s)
    out["inbound_quote"] = inbound_info(reveal=bool(caps["admin"]))
    return out


@router.put("/settings")
async def write_settings(body: SettingsIn, request: Request):
    actor, s, caps = await _ctx(request)
    if not caps["settings"]:
        raise HTTPException(status_code=403, detail="Only admins, the Operations Head or people an admin names can change travel settings")
    upd = {}
    if body.settings_access_ids is not None:   # pt.601 — who may open Travel settings: admins decide
        ids = list(dict.fromkeys(str(x).strip() for x in body.settings_access_ids if str(x).strip()))
        if ids != list(s.get("settings_access_ids") or []):
            if not caps["admin"]:
                raise HTTPException(status_code=403, detail="Only admins can change who opens Travel settings")
            found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, **ACTIVE_FILTER}, {"_id": 0, "employee_id": 1})}
            bad = [i for i in ids if i not in found]
            if bad:
                raise HTTPException(status_code=400, detail=f"Unknown or inactive employee ID(s): {', '.join(bad)}")
            upd["settings_access_ids"] = ids
    for k in ("operations_head_ids", "travel_desk_ids", "accounts_ids", "finance_head_ids"):
        v = getattr(body, k)
        if v is not None:
            ids = [str(x).strip() for x in v if str(x).strip()]
            if not ids and k != "finance_head_ids":
                raise HTTPException(status_code=400, detail=f"{k.replace('_', ' ')} needs at least one employee")
            found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, **ACTIVE_FILTER}, {"_id": 0, "employee_id": 1})}
            bad = [i for i in ids if i not in found]
            if bad:
                raise HTTPException(status_code=400, detail=f"Unknown or inactive employee ID(s): {', '.join(bad)}")
            upd[k] = ids
    for k in ("reapproval_limits", "hotel_cap_per_night", "per_diem_daily"):
        v = getattr(body, k)
        if v is not None:
            upd[k] = {c: _r2(v.get(c, s[k].get(c))) for c in CURRENCIES}
            if any(x < 0 for x in upd[k].values()):
                raise HTTPException(status_code=400, detail=f"{k.replace('_', ' ')} cannot be negative")
    if body.fx_per_aed is not None:
        fx = {}
        for c in ("INR", "USD"):
            val = float(body.fx_per_aed.get(c, s["fx_per_aed"].get(c)) or 0)
            if val <= 0:
                raise HTTPException(status_code=400, detail=f"Exchange rate for {c} must be above zero")
            fx[c] = round(val, 6)
        upd["fx_per_aed"] = fx
    if body.option_mode is not None:
        if body.option_mode not in ("three", "single"):
            raise HTTPException(status_code=400, detail="Option mode must be 'three' or 'single'")
        upd["option_mode"] = body.option_mode
    for k, lo, hi in (("quote_validity_days", 1, 30), ("sla_approver_hours", 1, 240), ("sla_desk_hours", 1, 240), ("passport_warn_months", 1, 12), ("min_advance_days", 0, 60), ("passport_nudge_repeat_days", 1, 60), ("digest_day", 1, 28), ("digest_hour_uae", 0, 23), ("reply_nudge_hours", 1, 10)):
        v = getattr(body, k)
        if v is not None:
            if not lo <= int(v) <= hi:
                raise HTTPException(status_code=400, detail=f"{k.replace('_', ' ')} must be between {lo} and {hi}")
            upd[k] = int(v)
    if body.class_by_grade is not None:
        cg = {}
        for g, c in body.class_by_grade.items():
            g2 = str(g).strip().upper()[:1]
            if g2 and c in CABINS:
                cg[g2] = c
        upd["class_by_grade"] = {**s["class_by_grade"], **cg}
    if body.desk_contact is not None:
        upd["desk_contact"] = str(body.desk_contact).strip()[:160]
    if body.hotel_accounts_email is not None:
        ems = [e.strip().lower() for e in re.split(r"[,;\s]+", body.hotel_accounts_email) if e.strip()]
        bad = [e for e in ems if not re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", e)]
        if bad:
            raise HTTPException(status_code=400, detail=f"Not a valid e-mail: {', '.join(bad)}")
        upd["hotel_accounts_email"] = ", ".join(dict.fromkeys(ems))[:300]
    if body.checkin_reminder_hour is not None:
        if not 6 <= int(body.checkin_reminder_hour) <= 21:
            raise HTTPException(status_code=400, detail="Check-in WhatsApp hour must be between 06 and 21 (UAE)")
        upd["checkin_reminder_hour"] = int(body.checkin_reminder_hour)
    if body.checkout_reminder_hour is not None:
        if not 6 <= int(body.checkout_reminder_hour) <= 21:
            raise HTTPException(status_code=400, detail="Check-out WhatsApp hour must be between 06 and 21 (UAE)")
        upd["checkout_reminder_hour"] = int(body.checkout_reminder_hour)
    if body.emergency_contact is not None:
        upd["emergency_contact"] = str(body.emergency_contact).strip()[:200]
    if body.policy_rules is not None:  # pt.355 — [{key, enabled, action, params}]
        from helpers import travel_policy
        known = {r["key"]: r for r in travel_policy.RULES}
        rules = []
        for r in body.policy_rules:
            k = str(r.get("key") or "")
            if k not in known:
                raise HTTPException(status_code=400, detail=f"Unknown policy rule '{k}'")
            action = str(r.get("action") or known[k]["default_action"])
            if action not in travel_policy.ACTIONS:
                raise HTTPException(status_code=400, detail=f"Rule '{known[k]['label']}': action must be flag, block or needs-Ops-Head")
            params = {}
            p = known[k].get("param")
            if p and (r.get("params") or {}).get(p["name"]) not in (None, ""):
                try:
                    val = float(r["params"][p["name"]])
                except (TypeError, ValueError):
                    raise HTTPException(status_code=400, detail=f"Rule '{known[k]['label']}': {p['label']} must be a number")
                if val < 0:
                    raise HTTPException(status_code=400, detail=f"Rule '{known[k]['label']}': {p['label']} cannot be negative")
                params[p["name"]] = val if p["type"] == "money" else int(val)
            rules.append({"key": k, "enabled": bool(r.get("enabled", True)), "action": action, "params": params})
        upd["policy_rules"] = rules
    for k in ("digest_recipient_ids", "hotel_reply_alert_ids"):
        v = getattr(body, k)
        if v is None:
            continue
        ids = list(dict.fromkeys(str(x).strip() for x in v if str(x).strip()))
        found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, **ACTIVE_FILTER}, {"_id": 0, "employee_id": 1})}
        bad = [i for i in ids if i not in found]
        if bad:
            raise HTTPException(status_code=400, detail=f"Unknown or inactive employee ID(s): {', '.join(bad)}")
        upd[k] = ids
    if body.vendors is not None:
        upd["vendors"] = [{"name": str(v.get("name") or "").strip()[:120], "type": str(v.get("type") or "agency")[:20], "contact": str(v.get("contact") or "").strip()[:160],
                           "country": str(v.get("country") or "")[:10]} for v in body.vendors if str(v.get("name") or "").strip()][:100]
    if body.delegates is not None:
        dl = []
        for d in body.delegates:
            f, t = str(d.get("for") or "").strip(), str(d.get("to") or "").strip()
            if f and t and f != t:
                dl.append({"for": f, "to": t, "until": _parse_date(d.get("until"))})
        upd["delegates"] = dl[:50]
    for k in ("notify_whatsapp", "notify_email", "passport_nudge_enabled", "digest_enabled", "desk_auto_assign", "quick_confirm_enabled", "checkin_reminder_enabled", "checkout_reminder_enabled", "reply_nudge_enabled"):
        v = getattr(body, k)
        if v is not None:
            upd[k] = bool(v)
    if body.desk_links is not None:
        links = []
        for l in body.desk_links:
            name, url = str(l.get("name") or "").strip()[:60], str(l.get("url") or "").strip()[:500]
            if name and url.startswith("http"):
                links.append({"name": name, "url": url, "kind": l.get("kind") if l.get("kind") in ("flight", "hotel", "other") else "other"})
        upd["desk_links"] = links[:20]
    if body.portal_catalog is not None:
        cat, seen = [], set()
        for l in body.portal_catalog[:60]:
            name, url = str(l.get("name") or "").strip()[:60], str(l.get("url") or "").strip()[:500]
            if not name or not url.startswith("http"):
                continue
            key = re.sub(r"[^a-z0-9]+", "-", str(l.get("key") or name).lower()).strip("-")[:40] or f"p{len(cat)}"
            if key in seen:
                continue
            seen.add(key)
            cat.append({"key": key, "name": name, "url": url, "kind": l.get("kind") if l.get("kind") in ("flight", "hotel", "other") else "other"})
        upd["portal_catalog"] = cat
    if body.desk_links_enabled is not None:
        keys = {l["key"] for l in (upd["portal_catalog"] if "portal_catalog" in upd else portal_catalog(s))}
        upd["desk_links_enabled"] = [k for k in body.desk_links_enabled if k in keys]
    if body.fare_watch_pct is not None:
        if not 0 <= int(body.fare_watch_pct) <= 200:
            raise HTTPException(status_code=400, detail="Fare watch must be between 0 (off) and 200 %")
        upd["fare_watch_pct"] = int(body.fare_watch_pct)
    if body.ocr_monthly_cap is not None:
        if not 0 <= int(body.ocr_monthly_cap) <= 100000:
            raise HTTPException(status_code=400, detail="Monthly OCR cap must be between 0 (no cap) and 100,000 receipts")
        upd["ocr_monthly_cap"] = int(body.ocr_monthly_cap)
    if upd:
        upd.update({"updated_at": _now(), "updated_by": _who(actor)})
        await db[SETTINGS_COLL].update_one({"key": "main"}, {"$set": upd}, upsert=True)
        await db[AUDIT].insert_one({"audit_id": str(uuid.uuid4()), "at": _now(), "by": _who(actor), "action": "settings_updated", "trip_id": None, "number": "", "note": ", ".join(sorted(k for k in upd if k not in ("updated_at", "updated_by")))})
        if "ocr_monthly_cap" in upd:
            from routes.travel_claims import _ocr_cap_alerts
            await _ocr_cap_alerts()   # pt.371 — a cap set below this month's usage alerts right away
    return await read_settings(request)


# ─────────────────────────────── me / people search ───────────────────────────────
@router.get("/me")
async def me(request: Request):
    actor, s, caps = await _ctx(request)
    eid = str(actor["employee_id"])
    enc, source = await _load_profile(eid)
    return {"employee_id": eid, "name": actor.get("name"), "role": actor.get("role"), "department": actor.get("department"), "designation": actor.get("designation"),
            "grade": actor.get("grade"), "country": _country_of(actor), "default_currency": COUNTRY_CURRENCY.get(_country_of(actor), "AED"), "caps": caps,
            "profile_source": source, "profile_missing": _missing(enc), "option_mode": s["option_mode"],
            "settings": {k: s[k] for k in ("reapproval_limits", "fx_per_aed", "quote_validity_days", "sla_approver_hours", "sla_desk_hours", "passport_warn_months", "min_advance_days", "passport_nudge_repeat_days", "passport_nudge_enabled", "class_by_grade", "hotel_cap_per_night", "per_diem_daily", "desk_contact")},
            "fx_text": {c: fx_rate_text(c, s) for c in CURRENCIES}, "currencies": [{"code": c, "label": CURRENCY_LABEL[c]} for c in CURRENCIES],
            "reasons": [{"key": k, "label": v} for k, v in REASONS.items()], "cabins": [{"key": k, "label": v} for k, v in CABINS.items()],
            "trip_types": [{"key": k, "label": v} for k, v in TRIP_TYPES.items()], "statuses": STATUSES,
            "ground_modes": [{"key": k, "label": v} for k, v in GROUND_MODES.items()],
            "allowed_cabin": _allowed_cabin([actor], s), "can_download": can_download(actor)}   # pt.576


@router.get("/people")
async def people_search(request: Request, q: str = ""):
    await _ctx(request)
    q = (q or "").strip()
    if len(q) < 2:
        return {"people": []}
    rx = {"$regex": re.escape(q), "$options": "i"}
    rows = await db.users.find({**ACTIVE_FILTER, "$or": [{"name": rx}, {"employee_id": rx}, {"designation": rx}, {"department": rx}]},
                               {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1, "branch_id": 1, "grade": 1}).sort("name", 1).to_list(12)
    return {"people": rows}


# ─────────────────────────────── requests ───────────────────────────────
class TravelerIn(ProfileIn):
    employee_id: str
    return_date: Optional[str] = None
    hotel_note: Optional[str] = None
    advance_amount: Optional[float] = 0
    per_diem_days: Optional[float] = 0
    per_diem_rate: Optional[float] = 0
    save_profile: Optional[bool] = True


class RequestIn(BaseModel):
    request_type: Optional[str] = "individual"
    travelers: List[TravelerIn]
    reason_category: str = "other"
    reason: str = ""
    cost_center: Optional[str] = ""
    project: Optional[str] = ""
    from_city: str = ""
    from_airport: Optional[str] = ""
    to_city: str = ""
    to_airport: Optional[str] = ""
    trip_type: Optional[str] = "return"
    depart_date: Optional[str] = None
    return_date: Optional[str] = None
    time_window: Optional[str] = ""
    multi_city: Optional[List[dict]] = []
    currency: Optional[str] = None
    flight_required: Optional[bool] = True
    cabin_class: Optional[str] = "economy"
    preferred_airline: Optional[str] = ""
    baggage: Optional[str] = ""
    hotel_required: Optional[bool] = False
    hotel_city: Optional[str] = ""
    check_in: Optional[str] = None
    check_out: Optional[str] = None
    hotel_area: Optional[str] = ""
    room_type: Optional[str] = ""
    sharing_ok: Optional[bool] = False
    preferred_hotel: Optional[str] = ""
    breakfast_needed: Optional[bool] = False   # pt.510 — guest preference sent to the hotels
    hotel_requests: Optional[str] = ""         # pt.510 — early check-in, late check-out, quiet room…
    transfer_needed: Optional[bool] = False
    notes: Optional[str] = ""
    budget_estimate: Optional[float] = None
    purchase_supplier: Optional[str] = ""      # pt.368 — reason "Purchase": who we buy from
    purchase_value: Optional[float] = None     # pt.368 — expected purchase value (trip currency)
    urgent: Optional[bool] = False
    link_to: Optional[str] = None
    submit: Optional[bool] = True
    travel_mode: Optional[str] = "air"
    ground_mode: Optional[str] = "taxi"
    within_city: Optional[bool] = False


def _grade_letter(g) -> str:
    return str(g or "").strip().upper()[:1]


def _allowed_cabin(people: list, s: dict) -> str:
    best = "economy"
    for p in people:
        c = (s.get("class_by_grade") or {}).get(_grade_letter(p.get("grade")), "economy")
        if CABIN_RANK.get(c, 0) > CABIN_RANK.get(best, 0):
            best = c
    return best


async def _line_manager(eid: str) -> Optional[str]:
    u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "manager_id": 1, "hod_id": 1, "director_id": 1, "department": 1})
    if not u:
        return None
    for key in ("manager_id", "hod_id", "director_id"):
        mid = str(u.get(key) or "").strip()
        if mid and mid != str(eid) and await db.users.find_one({"employee_id": mid, **ACTIVE_FILTER}, {"_id": 1}):
            return mid
    head = await get_department_head(u.get("department") or "")
    return str(head) if head and str(head) != str(eid) else None


async def _approval_chain(eid: str) -> List[dict]:
    """pt.362 — the two line approvals before the Operations Head, in order.
    Store staff: line manager → store director. HO staff: line manager → department head (HOD).
    Each step: {employee_id, label}. Self, inactive and duplicate approvers are skipped."""
    from helpers.org import HO_BRANCH, _branch_leaders
    eid = str(eid)
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "manager_id": 1, "hod_id": 1, "director_id": 1, "department": 1, "branch_id": 1})
    if not u:
        return []
    branch_id = str(u.get("branch_id") or "")
    store = bool(branch_id) and branch_id != HO_BRANCH
    b_mgr, b_dir = await _branch_leaders(branch_id) if branch_id else (None, None)
    steps = [(u.get("manager_id") or (b_mgr if store else None), "Line manager")]
    if store:
        steps.append((u.get("director_id") or b_dir, "Store director"))
    else:
        steps.append((u.get("hod_id") or await get_department_head(u.get("department") or ""), "Department head"))
    out: List[dict] = []
    for mid, label in steps:
        mid = str(mid or "").strip()
        if not mid or mid == eid or any(o["employee_id"] == mid for o in out):
            continue
        if await db.users.find_one({"employee_id": mid, **ACTIVE_FILTER}, {"_id": 1}):
            out.append({"employee_id": mid, "label": label})
    if not out:
        lm = await _line_manager(eid)
        if lm:
            out.append({"employee_id": lm, "label": "Line manager"})
    return out


async def _chain_gaps(eid: str) -> List[str]:
    """pt.364 — what HR must fill for this employee's travel approval chain to be complete (manager / store director / HOD)."""
    from helpers.org import HO_BRANCH, _branch_leaders
    u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "manager_id": 1, "hod_id": 1, "director_id": 1, "department": 1, "branch_id": 1})
    if not u:
        return []
    branch_id = str(u.get("branch_id") or "")
    store = bool(branch_id) and branch_id != HO_BRANCH
    b_mgr, b_dir = await _branch_leaders(branch_id) if branch_id else (None, None)

    async def active(mid) -> bool:
        return bool(mid) and bool(await db.users.find_one({"employee_id": str(mid), **ACTIVE_FILTER}, {"_id": 1}))
    gaps = []
    if not await active(u.get("manager_id") or (b_mgr if store else None)):
        gaps.append("no active line manager set" + (" (and none in Branch Management)" if store else ""))
    if store and not await active(u.get("director_id") or b_dir):
        gaps.append(f"no active store director set for {branch_id}")
    if not store and not await active(u.get("hod_id") or await get_department_head(u.get("department") or "")):
        gaps.append(f"no active department head for {u.get('department') or 'the department'}")
    return gaps


def _plan_chain(chain: List[dict], req: str, ops: list, ops_required: bool, now: Optional[str] = None) -> List[dict]:
    """pt.363 — mark each line step: approved (the requester's own step), skipped (held by the Operations Head / policy) or pending.
    The first pending step gets `since` — every step is timed from the moment it becomes current (reminders use it)."""
    now = now or _now()
    out: List[dict] = []
    for step in chain:
        aid = step["employee_id"]
        if aid == req:
            out.append({**step, "status": "approved", "auto": "raised by the " + step["label"].lower(), "at": now})
        elif aid in ops:
            out.append({**step, "status": "skipped", "auto": step["label"] + " is the Operations Head — approved at that stage"})
        elif ops_required:
            out.append({**step, "status": "skipped", "auto": "travel policy rule — goes straight to the Operations Head"})
        else:
            out.append({**step, "status": "pending"})
    first = next((c for c in out if c["status"] == "pending"), None)
    if first:
        first["since"] = now
    return out


@router.get("/approval-preview")
async def approval_preview(request: Request, travelers: str = "", mode: str = "air"):
    """pt.363 — who will approve, before submitting: per traveler the line chain as it would be planned for this requester,
    then the Operations Head and the travel desk. pt.364 — `mode=ground` (local travel): no Operations Head stage; chain gaps for HR."""
    actor, s, caps = await _ctx(request)
    req = str(actor["employee_id"])
    ground = mode == "ground"
    ops = [] if ground else s["operations_head_ids"]
    ids = [x.strip() for x in (travelers or "").split(",") if x.strip()] or [req]
    rows = []
    for eid in ids[:25]:
        u = await db.users.find_one({"employee_id": eid, **ACTIVE_FILTER}, {"_id": 0, "employee_id": 1, "name": 1})
        if not u:
            continue
        chain = [{k: v for k, v in c.items() if k not in ("since", "at")} for c in _plan_chain(await _approval_chain(eid), req, ops, False)]
        gaps = await _chain_gaps(eid)
        fix_log = await db.travel_notify_log.find_one({"kind": "chain_fix", "employee_id": eid, "at": {"$gte": (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()}}, {"_id": 0, "at": 1}) if gaps else None
        rows.append({"employee_id": eid, "name": u.get("name"), "chain": chain, "pending_count": len([c for c in chain if c["status"] == "pending"]),
                     "gaps": gaps, "fix_requested_at": (fix_log or {}).get("at")})
    names = {p["employee_id"]: p.get("name") for p in await _people(sorted({c["employee_id"] for r in rows for c in r["chain"]}))}
    for r in rows:
        for c in r["chain"]:
            c["name"] = names.get(c["employee_id"]) or c["employee_id"]
    note = ("Local travel: the line approvals are the whole chain — you pay the fares and claim them with receipts; Accounts settles the claim."
            if ground else "Travel policy rules (class above grade, late notice…) may add the Operations Head's confirmation or block the request.")
    return {"travelers": rows, "mode": "ground" if ground else "air", "ops_people": [] if ground else await _people(s["operations_head_ids"]),
            "desk_people": await _people(s["accounts_ids"] if ground else s["travel_desk_ids"]), "ops_auto": (req in s["operations_head_ids"]) and not ground,
            "sla_approver_hours": s["sla_approver_hours"], "hr_people": await _people([p["employee_id"] for p in await _hr_people()]),
            "note": f"Each approver gets a 09:00 digest of everything waiting on them (SLA {s['sla_approver_hours']} h). " + note}


async def _hr_people() -> list:
    from helpers.roster_sanity import hr_people
    rows = await hr_people()
    ids = {str(p.get("employee_id")) for p in rows} | {"110"}
    return [{"employee_id": i} for i in sorted(ids)]


class ChainFixIn(BaseModel):
    employee_id: str
    trip_id: Optional[str] = None


@router.post("/chain-fix")
async def chain_fix(body: ChainFixIn, request: Request):
    """pt.364 — "Ask HR to fix": WhatsApp + in-app to HR with a one-tap link to the employee's record (manager / store director / HOD missing)."""
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    eid = str(body.employee_id).strip()
    u = await db.users.find_one({"employee_id": eid, **ACTIVE_FILTER}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "department": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")
    gaps = await _chain_gaps(eid)
    if not gaps:
        return {"sent": False, "detail": "The approval chain for this employee is complete — nothing to fix"}
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    prev = await db.travel_notify_log.find_one({"kind": "chain_fix", "employee_id": eid, "at": {"$gte": since}}, {"_id": 0, "at": 1})
    if prev:
        return {"sent": False, "detail": f"HR was already asked at {prev['at'][11:16]} UTC today — give them a day", "gaps": gaps}
    rows = await tn.chain_fix_request(actor, u, gaps, s, body.trip_id)
    await audit(actor, "chain_fix_requested", {"trip_id": body.trip_id, "number": None}, f"{u.get('name')} ({eid}): {'; '.join(gaps)}")
    return {"sent": True, "gaps": gaps, "to": [r.get("name") for r in rows]}


@router.post("/requests/{trip_id}/lines/{eid}/escalate")
async def escalate_line(trip_id: str, eid: str, request: Request):
    """pt.364 — after two unanswered digests, the requester / traveler asks the Operations Head to step in: he is added as an approver of that line."""
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    line = next((t for t in _active_lines(doc) if t["employee_id"] == eid), None)
    if not line:
        raise HTTPException(status_code=404, detail="Traveler not on this request")
    me = str(actor["employee_id"])
    if not (me == str(doc["requested_by"]["employee_id"]) or me == eid or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the requester or the traveler can escalate")
    if not _escalatable(doc, line, s):
        raise HTTPException(status_code=400, detail="Escalation opens after two unanswered reminders at the current step")
    step = _current_step(line)
    now = _now()
    step.update({"escalated_at": now, "escalated_by": _who(actor)})
    line["approver_ids"] = sorted(set(line.get("approver_ids") or []) | set(s["operations_head_ids"]))
    doc["history"].append(_hist(actor, "escalated", f"{line['name']} · {step['label'].lower()} step waited {_hours_since(step.get('since')):.0f} h after {step.get('reminder_count')} reminders → Operations Head asked to step in"))
    await _save(doc)
    await audit(actor, "escalated", doc, f"{line['name']} · {step['label']}")
    tn.kick(tn.on_escalation(doc, line, step, actor, s))
    return await _public(doc, actor, caps, s)


@router.get("/requests/{trip_id}/nudges")
async def nudge_log(trip_id: str, request: Request):
    """pt.364 — "Nudges sent" panel: reminders, digests, escalations and HR chain-fix asks behind one trip, with WhatsApp ticks (travel desk / Ops Head / Accounts / admin)."""
    from routes.whatsapp_delivery import ticks_for, receipts_connected, can_see_delivery
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not (caps["manage"] or caps["accounts"]):
        raise HTTPException(status_code=403, detail="The nudge log is for the travel desk, the Operations Head and Accounts")
    kinds = ("approver_reminder", "approver_reminder_requester", "approver_digest", "approver_digest_requester", "escalation", "chain_fix", "desk_reminder", "quote_expiry", "passport_nudge", "approval_needed", "ops_needed", "reply_nudge")
    rows = await db.travel_notify_log.find({"$or": [{"trip_id": doc["trip_id"]}, {"trip_ids": doc["trip_id"]}], "kind": {"$in": list(kinds)}}, {"_id": 0}).sort("at", -1).to_list(200)
    eids = sorted({r.get("employee_id") for lg in rows for r in (lg.get("recipients") or []) if r.get("employee_id")})
    since = min((lg["at"] for lg in rows), default=None)
    sends = []
    if eids and since and can_see_delivery(actor):  # pt.516 — ticks for 007 + SuperAdmin only
        sends = await db.whatsapp_send_log.find({"source": "routes.travel_notify", "employee_id": {"$in": eids}, "sent_at": {"$gte": since[:19]}}, {"_id": 0}).to_list(500)
        conn = await receipts_connected()
        sends = await ticks_for(sends, conn["connected"])

    def tick_for(eid: str, kind: str, at: str):
        cands = [x for x in sends if x.get("employee_id") == eid and x.get("kind") == kind and abs(_hours_since(x["sent_at"]) - _hours_since(at)) * 60 < 3]
        return (sorted(cands, key=lambda x: x["sent_at"])[-1].get("tick") if cands else None)
    for lg in rows:
        for r in lg.get("recipients") or []:
            r["tick"] = tick_for(r.get("employee_id"), lg["kind"], lg["at"]) if r.get("whatsapp") == "sent" else None
    return {"rows": rows, "kinds": {"approver_reminder": "Approver reminder", "approver_reminder_requester": "Requester copy", "approver_digest": "Morning digest", "approver_digest_requester": "Requester digest",
                                     "escalation": "Escalated to the Operations Head", "chain_fix": "HR asked to fix the chain", "desk_reminder": "Travel desk reminder", "quote_expiry": "Quote expiry alert",
                                     "passport_nudge": "Passport / visa nudge", "approval_needed": "Approval request", "ops_needed": "Operations Head asked",
                                     "reply_nudge": "No reply from a hotel / agency"}}


async def _build_line(ti: TravelerIn, idx: int, trip: dict, actor: dict, caps: dict, s: dict, prev: Optional[dict]) -> dict:
    u = await _user(ti.employee_id)
    eid = u["employee_id"]
    base_enc = (prev or {}).get("profile") or (await _load_profile(eid))[0]
    incoming = {k: getattr(ti, k) for k in PROFILE_KEYS}
    enc = _merge_profile(base_enc, incoming)
    is_self = eid == str(actor.get("employee_id"))
    gave_details = any(incoming.get(k) not in (None, "") for k in PROFILE_KEYS)
    if ti.save_profile and gave_details and (is_self or caps["pii"]):
        await _save_profile(eid, enc, actor)
    cur = trip["currency"]
    rate = _r2(ti.per_diem_rate) or _r2((s.get("per_diem_daily") or {}).get(cur))
    days = float(ti.per_diem_days or 0)
    line = {
        "line_no": f"{idx + 1:02d}", "line_id": f"{trip.get('number') or 'NEW'}-{idx + 1:02d}", "employee_id": eid, "name": u.get("name"), "department": u.get("department"),
        "designation": u.get("designation"), "grade": u.get("grade"), "branch_id": u.get("branch_id"), "country": _country_of(u),
        "status": "pending", "approver_ids": (prev or {}).get("approver_ids") or [], "decision": None, "auto_approved": None,
        "confirmed": bool((prev or {}).get("confirmed")) or (is_self and gave_details), "confirmed_at": (prev or {}).get("confirmed_at") or (_now() if is_self and gave_details else None),
        "profile": enc, "missing": _missing(enc), "passport_warning": _passport_warning(_dec_profile(enc), trip.get("depart_date"), s),
        "exceptions": {"return_date": _parse_date(ti.return_date), "hotel_note": str(ti.hotel_note or "").strip()},
        "advance": {"amount": _r2(ti.advance_amount), "currency": cur},
        "per_diem": {"days": days, "rate": rate, "total": _r2(days * rate), "currency": cur},
        "ticket": (prev or {}).get("ticket"), "hotel": (prev or {}).get("hotel"),
    }
    return line


def _legs(raw: list) -> List[dict]:
    """pt.364 — multi-city legs: [{from_city, from_airport, to_city, to_airport, date}], dates must be in order."""
    legs = []
    for m in raw or []:
        if not str(m.get("to_city") or "").strip() or not str(m.get("from_city") or "").strip():
            continue
        legs.append({"from_city": str(m.get("from_city") or "").strip()[:80], "from_airport": str(m.get("from_airport") or "").strip().upper()[:8],
                     "to_city": str(m.get("to_city") or "").strip()[:80], "to_airport": str(m.get("to_airport") or "").strip().upper()[:8], "date": _parse_date(m.get("date"))})
    if len(legs) > 6:
        raise HTTPException(status_code=400, detail="A multi-city trip can have up to 6 legs")
    for i, leg in enumerate(legs):
        if not leg["date"]:
            raise HTTPException(status_code=400, detail=f"Leg {i + 1} ({leg['from_city']} → {leg['to_city']}) needs a date")
        if i and leg["date"] < legs[i - 1]["date"]:
            raise HTTPException(status_code=400, detail=f"Leg {i + 1} ({leg['from_city']} → {leg['to_city']}) is dated before leg {i}")
    return legs


def _route_text(doc: dict) -> str:
    if doc.get("travel_mode") == "ground" and doc.get("within_city"):
        return f"Within {doc.get('from_city')}"
    if doc.get("travel_mode") == "hotel":
        return f"Hotel · {(doc.get('hotel') or {}).get('city') or doc.get('to_city')}"
    legs = doc.get("multi_city") or []
    if doc.get("trip_type") == "multi_city" and legs:
        return " → ".join([legs[0]["from_city"]] + [lg["to_city"] for lg in legs])
    return f"{doc.get('from_city')} → {doc.get('to_city')}"


async def _build_request(body: RequestIn, actor: dict, caps: dict, s: dict, existing: Optional[dict]) -> dict:
    if not body.travelers:
        raise HTTPException(status_code=400, detail="Add at least one traveler")
    ids = [str(t.employee_id).strip() for t in body.travelers]
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=400, detail="A traveler is listed twice")
    if len(ids) > 25:
        raise HTTPException(status_code=400, detail="A group request can carry up to 25 travelers")
    if body.reason_category not in REASONS:
        raise HTTPException(status_code=400, detail="Choose a reason for travel")
    if len((body.reason or "").strip()) < 5:
        raise HTTPException(status_code=400, detail="Describe the reason for travel (at least 5 characters)")
    purchase = None
    if body.reason_category == "purchase":
        supplier = str(body.purchase_supplier or "").strip()[:120]
        if len(supplier) < 2:
            raise HTTPException(status_code=400, detail="Purchase trips need the supplier / vendor you are buying from")
        pv = _r2(body.purchase_value) if body.purchase_value not in (None, "") else None
        if pv is not None and pv < 0:
            raise HTTPException(status_code=400, detail="Expected purchase value cannot be negative")
        purchase = {"supplier": supplier, "value": pv or None}
    ground = body.travel_mode == "ground"
    trip_type = body.trip_type if body.trip_type in TRIP_TYPES else "return"
    legs = _legs(body.multi_city) if trip_type == "multi_city" and not ground else []
    if trip_type == "multi_city" and not ground:
        if len(legs) < 2:
            raise HTTPException(status_code=400, detail="A multi-city trip needs at least 2 legs — use the + button to add each leg")
        body.from_city, body.from_airport, body.to_city, body.to_airport = legs[0]["from_city"], legs[0]["from_airport"], legs[0]["to_city"], legs[0]["to_airport"]
        body.depart_date, body.return_date = legs[0]["date"], legs[-1]["date"]
    if ground and body.within_city and (body.from_city or "").strip():
        body.to_city = body.to_city or body.from_city
    hotel_mode = body.travel_mode == "hotel"   # pt.509 — hotel booking only: the stay dates are the trip dates
    if hotel_mode:
        city, ci0, co0 = (body.hotel_city or body.to_city or "").strip(), _parse_date(body.check_in), _parse_date(body.check_out)
        if not city:
            raise HTTPException(status_code=400, detail="Hotel city is required")
        if not ci0 or not co0:
            raise HTTPException(status_code=400, detail="Check-in and check-out dates are required")
        if co0 <= ci0:
            raise HTTPException(status_code=400, detail="Check-out must be after check-in")
        body.from_city = body.to_city = body.hotel_city = city
        body.depart_date, body.return_date, body.check_in, body.check_out = ci0, co0, ci0, co0
        body.flight_required, body.hotel_required, body.transfer_needed, trip_type = False, True, False, "return"
    if not (body.from_city or "").strip() or not (body.to_city or "").strip():
        raise HTTPException(status_code=400, detail="From and To city are required")
    dep = _parse_date(body.depart_date)
    if not dep:
        raise HTTPException(status_code=400, detail="Departure date is required (DD/MM/YYYY)")
    ret = _parse_date(body.return_date)
    if trip_type == "return" and not ret and not ground:
        raise HTTPException(status_code=400, detail="Return date is required for a return trip")
    if ret and ret < dep:
        raise HTTPException(status_code=400, detail="Return date cannot be before departure")
    cur = _norm_cur(body.currency or COUNTRY_CURRENCY.get(_country_of(actor), "AED"))
    cabin = body.cabin_class if body.cabin_class in CABINS and not ground else "economy"
    flight_required = bool(body.flight_required) and not ground
    hotel_required = bool(body.hotel_required) and not ground
    ci, co = _parse_date(body.check_in), _parse_date(body.check_out)
    if hotel_required:
        ci, co = ci or dep, co or ret or dep
        if co < ci:
            raise HTTPException(status_code=400, detail="Hotel check-out cannot be before check-in")
    nights = max(0, (_d(co) - _d(ci)).days) if hotel_required and ci and co else 0
    doc = dict(existing) if existing else {"trip_id": str(uuid.uuid4()), "number": None, "created_at": _now(), "history": [], "status": "draft",
                                            "requested_by": _who(actor), "requester_country": _country_of(actor), "approvals": [], "options": {"flight": [], "hotel": []},
                                            "selection": None, "booking": None, "bill": None, "changes": [], "possible_group": []}
    doc.update({
        "request_type": "group" if len(ids) > 1 else "individual",
        "travel_mode": "ground" if ground else "hotel" if hotel_mode else "air", "ground_mode": (body.ground_mode if body.ground_mode in GROUND_MODES else "taxi") if ground else None, "within_city": bool(body.within_city) if ground else False,
        "reason_category": body.reason_category, "reason_label": REASONS[body.reason_category], "reason": body.reason.strip()[:1000],
        "cost_center": str(body.cost_center or "").strip()[:80], "project": str(body.project or "").strip()[:120],
        "from_city": body.from_city.strip()[:80], "from_airport": str(body.from_airport or "").strip().upper()[:8], "to_city": body.to_city.strip()[:80], "to_airport": str(body.to_airport or "").strip().upper()[:8],
        "trip_type": trip_type, "depart_date": dep, "return_date": ret, "time_window": str(body.time_window or "").strip()[:80],
        "multi_city": legs,
        "currency": cur,
        "flight": {"required": flight_required, "cabin_class": cabin, "preferred_airline": str(body.preferred_airline or "").strip()[:80], "baggage": str(body.baggage or "").strip()[:120],
                   "status": ((existing or {}).get("flight") or {}).get("status") if existing and (existing.get("status") not in EDITABLE) else ("pending" if flight_required else "not_required")},
        "hotel": {"required": hotel_required, "city": str(body.hotel_city or body.to_city or "").strip()[:80], "check_in": ci if hotel_required else None, "check_out": co if hotel_required else None, "nights": nights,
                  "area": str(body.hotel_area or "").strip()[:160], "room_type": str(body.room_type or "").strip()[:60], "sharing_ok": bool(body.sharing_ok), "preferred_hotel": str(body.preferred_hotel or "").strip()[:120],
                  "breakfast_needed": bool(body.breakfast_needed), "requests": str(body.hotel_requests or "").strip()[:300],
                  "status": ((existing or {}).get("hotel") or {}).get("status") if existing and (existing.get("status") not in EDITABLE) else ("pending" if hotel_required else "not_required")},
        "other": {"transfer_needed": bool(body.transfer_needed) and not ground, "notes": str(body.notes or "").strip()[:1000]},
        "budget_estimate": _r2(body.budget_estimate) if body.budget_estimate not in (None, "") else None,
        "purchase": {**purchase, "currency": cur} if purchase else None,
        "urgent": bool(body.urgent), "linked_trip_id": body.link_to or (existing or {}).get("linked_trip_id"), "updated_at": _now(),
    })
    doc["route"] = _route_text(doc)
    prev_lines = {t["employee_id"]: t for t in (existing or {}).get("travelers") or []}
    doc["travelers"] = [await _build_line(t, i, doc, actor, caps, s, prev_lines.get(str(t.employee_id).strip())) for i, t in enumerate(body.travelers)]
    warnings = []
    if ground or hotel_mode:
        # pt.364 — no passport step, no flight / hotel; the traveler pays and claims the fare with receipts after the trip
        for t in doc["travelers"]:
            t.update({"missing": [], "passport_warning": None, "confirmed": True, "confirmed_at": t.get("confirmed_at") or _now()})
    else:
        if (_d(dep) - date.today()).days < int(s.get("min_advance_days") or 0):
            warnings.append(f"Less than {s.get('min_advance_days')} days' notice — fares may be higher")
    allowed = _allowed_cabin(doc["travelers"], s)
    if CABIN_RANK.get(cabin, 0) > CABIN_RANK.get(allowed, 0):
        warnings.append(f"{CABINS[cabin]} is above the {CABINS[allowed]} class allowed for the travelers' grade — the Operations Head will be asked to confirm")
    for t in doc["travelers"]:
        if t.get("passport_warning"):
            warnings.append(f"{t['name']}: {t['passport_warning']}")
    doc["warnings"] = warnings
    doc["allowed_cabin"] = allowed
    doc["advance_total"] = _r2(sum(t["advance"]["amount"] for t in doc["travelers"]))
    doc["per_diem_total"] = _r2(sum(t["per_diem"]["total"] for t in doc["travelers"]))
    if body.link_to:
        linked = await db[REQ].find_one({"trip_id": body.link_to}, {"_id": 0, "number": 1})
        doc["linked_trip_number"] = linked.get("number") if linked else None
    return doc


async def _flag_possible_group(doc: dict):
    """Two separate requests for the same destination within a day of each other → flag them to the desk."""
    dep = _d(doc.get("depart_date"))
    if not dep:
        return
    rx = {"$regex": f"^{re.escape(doc.get('to_city') or '')}$", "$options": "i"}
    others = await db[REQ].find({"trip_id": {"$ne": doc["trip_id"]}, "to_city": rx, "status": {"$in": list(LIVE)},
                                 "depart_date": {"$gte": (dep - timedelta(days=1)).isoformat(), "$lte": (dep + timedelta(days=1)).isoformat()}},
                                {"_id": 0, "trip_id": 1, "number": 1}).to_list(10)
    doc["possible_group"] = [{"trip_id": o["trip_id"], "number": o["number"]} for o in others]
    for o in others:
        await db[REQ].update_one({"trip_id": o["trip_id"], "possible_group.trip_id": {"$ne": doc["trip_id"]}}, {"$push": {"possible_group": {"trip_id": doc["trip_id"], "number": doc["number"]}}})


async def _submit(doc: dict, actor: dict, s: dict) -> dict:
    """pt.362 — each traveler walks a 2-step line chain (store: line manager → store director · HO: line manager → HOD) before the
    Operations Head. The requester's own submission counts as his approval step; a step held by the Operations Head is taken at
    that stage. pt.355 — policy rules run first: block → 400, ops → straight to the Operations Head, flag → warnings."""
    from helpers import travel_policy
    ground = doc.get("travel_mode") == "ground"
    pol = {"blocked": [], "flags": [], "ops": [], "ops_required": False} if ground or doc.get("travel_mode") == "hotel" else await travel_policy.evaluate_submit(doc, s)
    if pol["blocked"]:
        raise HTTPException(status_code=400, detail="Travel policy: " + " · ".join(pol["blocked"]))
    doc["policy"] = pol
    doc["warnings"] = [f"{t['name']}: {t['passport_warning']}" for t in _active_lines(doc) if t.get("passport_warning")] + pol["flags"] + [f"Needs the Operations Head: {m}" for m in pol["ops"]]
    req = str(doc["requested_by"]["employee_id"])
    ops = [] if ground else s["operations_head_ids"]  # pt.364 — local travel has no Operations Head stage: every line step is a real approval
    pending_ids = set()
    now = _now()
    for t in doc["travelers"]:
        if t["status"] == "removed":
            continue
        chain = await _approval_chain(t["employee_id"])
        t["chain"] = _plan_chain(chain, req, ops, pol["ops_required"], now)
        t["decisions"] = []
        done = [c for c in t["chain"] if c["status"] != "pending"]
        remaining = [c for c in t["chain"] if c["status"] == "pending"]
        if not chain:
            t.update({"status": "approved", "approver_ids": [], "auto_approved": "no line manager above — goes to the Operations Head"})
        elif not remaining:
            t.update({"status": "approved", "approver_ids": [chain[-1]["employee_id"]], "auto_approved": "; ".join(d["auto"] for d in done if d.get("auto"))})
        else:
            t.update({"status": "pending", "approver_ids": [remaining[0]["employee_id"]], "auto_approved": "; ".join(d["auto"] for d in done if d.get("auto")) or None, "decision": None})
            pending_ids.add(remaining[0]["employee_id"])
    if not any(t["status"] != "removed" for t in doc["travelers"]):
        raise HTTPException(status_code=400, detail="Every traveler has been removed")
    if pending_ids:
        doc["status"] = "pending_line_manager"
    elif ground and any(t.get("chain") for t in _active_lines(doc)):
        doc["status"] = "approved"  # every line step was the requester's own — nothing left to approve
    elif req in s["operations_head_ids"]:
        doc["status"] = "approved" if ground else "with_travel_desk"
        doc["approvals"].append({"stage": "operations_head", "by": doc["requested_by"], "at": now, "action": "approve", "comment": "Raised by the Operations Head", "auto": True})
    else:
        doc["status"] = "pending_operations_head"
    doc["submitted_at"] = now
    doc["stage_since"] = now
    doc["reminders"] = {}
    doc["history"].append(_hist(actor, "submitted", f"{len([t for t in doc['travelers'] if t['status'] != 'removed'])} traveler(s) · {STATUSES[doc['status']]}" + (f" · policy: {'; '.join(pol['ops'])}" if pol["ops_required"] else "") + (f" · flags: {'; '.join(pol['flags'])}" if pol["flags"] else "")))
    await _flag_possible_group(doc)
    return doc


def _active_lines(doc: dict) -> list:
    return [t for t in doc.get("travelers") or [] if t.get("status") != "removed"]


def _current_step(line: dict) -> Optional[dict]:
    """pt.363 — the chain step a pending line is waiting at (None for pre-chain requests)."""
    return next((c for c in line.get("chain") or [] if c.get("status") == "pending" and c["employee_id"] in (line.get("approver_ids") or [])), None)


def _hours_since(iso: Optional[str], default: float = 0.0) -> float:
    """Hours elapsed since an ISO timestamp; `default` when missing/invalid (pass a large value for "never happened yet")."""
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(str(iso).replace("Z", "+00:00"))).total_seconds() / 3600
    except (TypeError, ValueError):
        return default


NEVER = 1e9


def _sla(doc: dict, s: dict) -> dict:
    since = doc.get("stage_since") or doc.get("updated_at") or doc.get("created_at")
    if doc.get("status") == "pending_line_manager":
        # pt.363 — timed from the moment the longest-waiting line reached its CURRENT step (store director / HOD), not from submission
        starts = [(_current_step(t) or {}).get("since") for t in _active_lines(doc) if t.get("status") == "pending"]
        starts = [x for x in starts if x]
        if starts:
            since = min(starts)
    hrs = _hours_since(since)
    limit = {"pending_line_manager": s["sla_approver_hours"], "pending_operations_head": s["sla_approver_hours"], "pending_reapproval": s["sla_approver_hours"],
             "with_travel_desk": s["sla_desk_hours"], "option_selected": s["sla_desk_hours"]}.get(doc.get("status"))
    return {"hours": round(hrs, 1), "limit_hours": limit, "breached": bool(limit and hrs > limit), "since": since}


def _selection_total(doc: dict) -> float:
    sel = doc.get("selection") or {}
    return _r2(sel.get("total"))


def _file_pub(f: dict) -> dict:
    return {k: v for k, v in f.items() if k not in ("storage_path",)}


async def _files_for(trip_id: str) -> list:
    return await db[FILES].find({"trip_id": trip_id, "deleted": {"$ne": True}}, {"_id": 0}).sort("at", 1).to_list(200)


def _escalatable(doc: dict, line: dict, s: dict) -> bool:
    """pt.364 — a line can be escalated to the Operations Head once its current step has been reminded twice and nobody acted."""
    if doc.get("status") != "pending_line_manager" or line.get("status") != "pending":
        return False
    step = _current_step(line)
    return bool(step and int(step.get("reminder_count") or 0) >= 2 and not step.get("escalated_at") and step["employee_id"] not in s["operations_head_ids"])


def _can(doc: dict, actor: dict, caps: dict, s: dict) -> dict:
    eid = str(actor.get("employee_id") or "")
    st = doc.get("status")
    ground = doc.get("travel_mode") == "ground"
    is_req = eid == str(doc["requested_by"]["employee_id"])
    my_lines = [t["employee_id"] for t in _active_lines(doc) if t["employee_id"] == eid]
    decide_lines = [t["employee_id"] for t in _active_lines(doc) if t["status"] == "pending" and _can_act_for(actor, caps, t.get("approver_ids") or [], s)] if st == "pending_line_manager" else []
    ops_turn = st in ("pending_operations_head", "pending_reapproval") and _can_act_for(actor, caps, s["operations_head_ids"], s)
    desk = caps["desk"] or caps["admin"]
    hotel = doc.get("travel_mode") == "hotel"
    pm = (doc.get("hotel_booking") or {}).get("payment_mode") or "prepaid"   # pt.510 — prepaid · bill_after · pay_at_checkin
    return {
        "edit": (is_req or caps["admin"]) and st in EDITABLE,
        "submit": (is_req or caps["admin"]) and st in EDITABLE,
        "withdraw": (is_req or caps["admin"]) and st in APPROVAL_STAGES[:2],
        "decide_lines": decide_lines, "decide_ops": ops_turn,
        "escalate_lines": [t["employee_id"] for t in _active_lines(doc) if (is_req or t["employee_id"] == eid or caps["admin"]) and _escalatable(doc, t, s)],
        "remove_traveler": (ops_turn or bool(decide_lines) or ((is_req or caps["admin"]) and st in APPROVAL_STAGES[:2])) and len(_active_lines(doc)) > 1,
        "confirm_lines": (my_lines + ([t["employee_id"] for t in _active_lines(doc) if t["employee_id"] not in my_lines] if caps["pii"] else []) if st in LIVE or st in EDITABLE else []) if not (ground or hotel) else [],
        "select": (is_req or caps["admin"] or desk) and st == "options_sent",
        "select_on_behalf": desk and st == "options_sent",
        "request_alternatives": (is_req or caps["admin"]) and st in ("options_sent", "option_selected"),
        "desk": desk and st in DESK_ACTIVE, "options": desk and st in ("with_travel_desk", "options_sent"),
        "book": desk and st in (("payment_sent", "booked") if hotel else ("option_selected", "booked", "with_travel_desk", "options_sent")),
        "hotel_send": desk and hotel and st in ("option_selected", "hotel_requested"),
        "hotel_reply": desk and hotel and st in ("hotel_requested", "payment_sent"),
        "hotel_pay": (caps["accounts"] or caps["admin"]) and hotel and st == "hotel_confirmed",
        "hotel_ask": desk and bool((doc.get("hotel") or {}).get("required")) and st in ("with_travel_desk", "options_sent"),
        "hotel_send_options": desk and hotel and st in ("with_travel_desk", "options_sent") and any(h.get("status") == "replied" for h in (doc.get("hotel_rfq") or {}).get("hotels") or []),
        "upload_docs": desk and st in DESK_ACTIVE + ("bill_submitted", "cancelled"),
        "changes": desk and st in ("booked", "bill_submitted", "cancelled", "paid"),
        "raise_change": (is_req or bool(my_lines)) and st in ("booked", "bill_submitted"),
        "cancel": desk and st in DESK_ACTIVE,
        "submit_bill": desk and (not hotel or pm == "bill_after") and st in ("booked", "cancelled") and (not doc.get("bill") or (doc.get("bill") or {}).get("status") == "returned"),
        "accounts_decide": (caps["accounts"] or caps["admin"]) and st == "bill_submitted",
        "attach": (is_req or desk) and st not in ("paid", "rejected"),
        "reveal_pii": caps["pii"],
        "trip_pack": bool(doc.get("booking")) and (is_req or bool(my_lines) or can_download(actor)),   # pt.576 — managers / employees: own trip only
        "claim": bool(my_lines) and (not hotel or pm == "pay_at_checkin") and st in (("approved", "paid") if ground else ("booked", "bill_submitted", "paid")),
        "nudge_log": caps["manage"] or caps["accounts"],
    }


async def _public(doc: dict, actor: dict, caps: dict, s: dict, files: Optional[list] = None) -> dict:
    eid = str(actor.get("employee_id") or "")
    files = files if files is not None else await _files_for(doc["trip_id"])
    out = {k: v for k, v in doc.items() if k not in ("travelers",)}
    out["travelers"] = []
    if not caps["view_all"]:
        out.pop("quote_inbox", None)
        out.pop("hotel_rfq", None)  # pt.509 — hotel e-mails / enquiry internals stay with the desk; the requester sees the options
        if out.get("hotel_booking"):
            hb = out["hotel_booking"]
            pick = lambda v, ks: {k: v.get(k) for k in ks} if v else None  # noqa: E731
            out["hotel_booking"] = {"hotel": {"name": (hb.get("hotel") or {}).get("name")}, "requested_at": hb.get("requested_at"), "payment_mode": hb.get("payment_mode") or "prepaid", "declined": pick(hb.get("declined"), ("at", "note")),
                                    "confirm": pick(hb.get("confirm"), ("at", "amount", "currency", "confirmation_no")), "payment": pick(hb.get("payment"), ("at", "amount", "currency", "paid_on")),
                                    "final": pick(hb.get("final"), ("at", "confirmation_no"))}
        out.pop("ticket_inbox", None)  # pt.427 — agency e-ticket mails are the desk's until confirmed
        files = [f for f in files if not f.get("pending_review")]
    for t in doc.get("travelers") or []:
        reveal = caps["pii"] or t["employee_id"] == eid
        docs = [_file_pub(f) for f in files if f.get("employee_id") == t["employee_id"] and f.get("kind") in ("eticket", "passport", "visa", "id")]
        if not reveal:
            docs = [d for d in docs if d["kind"] == "eticket"]
        out["travelers"].append({**{k: v for k, v in t.items() if k != "profile"}, "profile": _pub_profile(t.get("profile") or {}, reveal), "documents": docs, "is_me": t["employee_id"] == eid})
    out["files"] = [_file_pub(f) for f in files if f.get("kind") in ("voucher", "attachment", "vendor_invoice", "other", "hotel_reply", "payment_proof") and (f.get("kind") != "vendor_invoice" or caps["view_all"] or eid == doc["requested_by"]["employee_id"])]
    out["status_label"] = STATUSES.get(doc.get("status"), doc.get("status"))
    out["next_by"] = NEXT_BY.get(doc.get("status"), "")
    out["sla"] = _sla(doc, s)
    out["can"] = _can(doc, actor, caps, s)
    out["currency_label"] = CURRENCY_LABEL.get(doc.get("currency"), doc.get("currency"))
    out["fx_text"] = fx_rate_text(doc.get("currency"), s)
    out["selection_total_aed"] = to_aed(_selection_total(doc), doc.get("currency"), s)
    out["approver_people"] = await _people(sorted({a for t in _active_lines(doc) for a in (t.get("approver_ids") or [])} | {c["employee_id"] for t in _active_lines(doc) for c in (t.get("chain") or [])}))
    _names = {p["employee_id"]: p.get("name") for p in out["approver_people"]}
    for t in out.get("travelers") or []:
        cur = _current_step(t) if t.get("status") == "pending" else None
        t["chain"] = [{**c, "name": _names.get(c["employee_id"]) or c["employee_id"],
                       **({"current": True, "waiting_hours": round(_hours_since(c.get("since") or doc.get("stage_since")), 1)} if cur is c else {})} for c in (t.get("chain") or [])]
    out["ops_people"] = await _people(s["operations_head_ids"])
    out["desk_people"] = await _people(s["travel_desk_ids"])
    out["desk_contact"] = s.get("desk_contact") or ""
    out["option_mode"] = doc.get("option_mode") or s.get("option_mode") or "three"
    if not caps["view_all"]:
        out["possible_group"] = []
    if doc.get("booking"):
        out["itinerary"] = itinerary_text(doc, s)
    return out


def itinerary_text(doc: dict, s: dict) -> str:
    bk = doc.get("booking") or {}
    sel = doc.get("selection") or {}
    fo = next((o for o in (doc.get("options") or {}).get("flight", []) if o.get("option_id") == sel.get("flight_option_id")), None) or {}
    ho = next((o for o in (doc.get("options") or {}).get("hotel", []) if o.get("option_id") == sel.get("hotel_option_id")), None) or {}
    lines = [f"Trip {doc.get('number')} · {doc.get('from_city')} ({doc.get('from_airport') or '—'}) → {doc.get('to_city')} ({doc.get('to_airport') or '—'}) · {ddmmyyyy(doc.get('depart_date'))}" + (f" – {ddmmyyyy(doc.get('return_date'))}" if doc.get("return_date") else ""),
             "Travelers: " + ", ".join(t["name"] for t in _active_lines(doc))]
    if (doc.get("flight") or {}).get("status") == "booked":
        fl = bk.get("flight") or {}
        lines.append(f"Flight: {fo.get('airline') or fl.get('airline') or '—'} {fo.get('flight_numbers') or ''} · dep {fo.get('depart_at') or '—'} · arr {fo.get('arrive_at') or '—'} · PNR {fl.get('pnr') or '—'}")
        for t in _active_lines(doc):
            if (t.get("ticket") or {}).get("ticket_no"):
                lines.append(f"  {t['name']}: ticket {t['ticket']['ticket_no']}")
    if (doc.get("hotel") or {}).get("status") == "booked":
        ht = bk.get("hotel") or {}
        lines.append(f"Hotel: {ho.get('name') or ht.get('name') or '—'}, {ho.get('address') or ''} · check-in {ddmmyyyy((doc.get('hotel') or {}).get('check_in'))} · check-out {ddmmyyyy((doc.get('hotel') or {}).get('check_out'))} · confirmation {ht.get('confirmation_no') or '—'}")
    lines.append(f"Travel desk: {s.get('desk_contact') or 'see the Travel module'}")
    return "\n".join(lines)


def _summary(doc: dict, s: dict) -> dict:
    keys = ("trip_id", "number", "request_type", "status", "requested_by", "from_city", "to_city", "from_airport", "to_airport", "depart_date", "return_date", "currency",
            "reason_label", "urgent", "updated_at", "submitted_at", "flight", "hotel", "budget_estimate", "possible_group", "linked_trip_number",
            "route", "travel_mode", "ground_mode", "within_city", "trip_type", "multi_city", "desk_handler", "purchase")
    out = {k: doc.get(k) for k in keys}
    out["status_label"] = STATUSES.get(doc.get("status"), doc.get("status"))
    out["next_by"] = NEXT_BY.get(doc.get("status"), "")
    out["travelers"] = [{"employee_id": t["employee_id"], "name": t["name"], "status": t["status"], "confirmed": t.get("confirmed"), "department": t.get("department")} for t in doc.get("travelers") or []]
    out["traveler_count"] = len(_active_lines(doc))
    out["selection_total"] = _selection_total(doc)
    out["bill_total"] = _r2((doc.get("bill") or {}).get("total")) if doc.get("bill") else None
    out["bill_status"] = (doc.get("bill") or {}).get("status") if doc.get("bill") else None
    out["sla"] = _sla(doc, s)
    return out


async def _get(trip_id: str, actor: dict, caps: dict, s: dict) -> dict:
    doc = await db[REQ].find_one({"$or": [{"trip_id": trip_id}, {"number": trip_id}]}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Travel request not found")
    eid = str(actor.get("employee_id") or "")
    involved = eid == str(doc["requested_by"]["employee_id"]) or any(t["employee_id"] == eid or eid in (t.get("approver_ids") or []) for t in doc.get("travelers") or [])
    if not (caps["view_all"] or involved or _delegate_ok(eid, [a for t in doc.get("travelers") or [] for a in (t.get("approver_ids") or [])] + s["operations_head_ids"], s)):
        raise HTTPException(status_code=403, detail="You are not part of this travel request")
    return doc


async def _save(doc: dict):
    doc["updated_at"] = _now()
    await db[REQ].replace_one({"trip_id": doc["trip_id"]}, doc, upsert=True)


async def _assign_number(doc: dict):
    """TR number is taken only once the request is accepted (a policy block must not burn a number)."""
    doc["number"] = await next_number("TR")
    for i, t in enumerate(doc.get("travelers") or []):
        t["line_id"] = f"{doc['number']}-{i + 1:02d}"


@router.post("/requests")
async def create_request(body: RequestIn, request: Request):
    from routes import travel_notify as tn
    from helpers import travel_policy
    actor, s, caps = await _ctx(request)
    doc = await _build_request(body, actor, caps, s, None)
    if body.submit:
        pol = await travel_policy.evaluate_submit(doc, s)
        if pol["blocked"]:
            raise HTTPException(status_code=400, detail="Travel policy: " + " · ".join(pol["blocked"]))
    await _assign_number(doc)
    doc["history"].append(_hist(actor, "created", f"{doc['request_type']} · {len(doc['travelers'])} traveler(s)"))
    if body.submit:
        await _submit(doc, actor, s)
    await _save(doc)
    await audit(actor, "submitted" if body.submit else "created", doc, f"{doc['from_city']} → {doc['to_city']} · {ddmmyyyy(doc['depart_date'])}")
    if body.submit:
        tn.kick(tn.on_submitted(doc, actor, s))
    return await _public(doc, actor, caps, s)


@router.get("/requests")
async def list_requests(request: Request, status: Optional[str] = None, q: Optional[str] = None, scope: str = "auto", country: Optional[str] = None, limit: int = 200):
    actor, s, caps = await _ctx(request)
    eid = str(actor["employee_id"])
    filt: dict = {}
    if not (caps["view_all"] and scope != "mine"):
        filt["$or"] = [{"requested_by.employee_id": eid}, {"travelers.employee_id": eid}, {"travelers.approver_ids": eid}]
    if status:
        filt["status"] = {"$in": status.split(",")}
    if country:
        filt["requester_country"] = country
    if q:
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        filt["$and"] = [{"$or": [{"number": rx}, {"to_city": rx}, {"from_city": rx}, {"travelers.name": rx}, {"requested_by.name": rx}, {"reason": rx}]}]
    rows = await db[REQ].find(filt, {"_id": 0, "history": 0}).sort("updated_at", -1).to_list(max(1, min(limit, 500)))
    return {"requests": [_summary(r, s) for r in rows], "count": len(rows)}


@router.get("/my")
async def my_inbox(request: Request):
    actor, s, caps = await _ctx(request)
    eid = str(actor["employee_id"])
    mine = await db[REQ].find({"$or": [{"requested_by.employee_id": eid}, {"travelers.employee_id": eid}]}, {"_id": 0, "history": 0}).sort("updated_at", -1).to_list(100)
    approvals = []
    async for r in db[REQ].find({"status": {"$in": list(APPROVAL_STAGES)}}, {"_id": 0, "history": 0}).sort("submitted_at", 1):
        c = _can(r, actor, caps, s)
        if c["decide_lines"] or c["decide_ops"]:
            approvals.append({**_summary(r, s), "my_lines": c["decide_lines"], "ops_turn": c["decide_ops"]})
    selections = [_summary(r, s) for r in mine if r["status"] == "options_sent" and r["requested_by"]["employee_id"] == eid]
    confirm_needed = [{"trip_id": r["trip_id"], "number": r["number"], "to_city": r["to_city"], "depart_date": r["depart_date"], "missing": t.get("missing") or []}
                      for r in mine for t in _active_lines(r) if t["employee_id"] == eid and not t.get("confirmed") and r["status"] in LIVE]
    out = {"mine": [_summary(r, s) for r in mine], "approvals": approvals, "selections": selections, "confirm_needed": confirm_needed, "caps": caps,
           "counts": {"approvals": len(approvals), "selections": len(selections), "confirm_needed": len(confirm_needed), "live": len([r for r in mine if r["status"] in LIVE])}}
    if caps["manage"]:
        out["counts"]["desk_queue"] = await db[REQ].count_documents({"status": {"$in": list(DESK_ACTIVE)}})
    if caps["accounts"] or caps["admin"]:
        out["counts"]["accounts_queue"] = await db[REQ].count_documents({"status": "bill_submitted"})
    return out


@router.get("/requests/{trip_id}")
async def get_request(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    return await _public(doc, actor, caps, s)


@router.put("/requests/{trip_id}")
async def update_request(trip_id: str, body: RequestIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not _can(doc, actor, caps, s)["edit"]:
        raise HTTPException(status_code=403, detail="This request can only be edited by the requester while it is a draft or sent back")
    doc = await _build_request(body, actor, caps, s, doc)
    doc["history"].append(_hist(actor, "edited"))
    if body.submit:
        await _submit(doc, actor, s)
    await _save(doc)
    await audit(actor, "resubmitted" if body.submit else "edited", doc)
    if body.submit:
        tn.kick(tn.on_submitted(doc, actor, s))
    return await _public(doc, actor, caps, s)


class NoteIn(BaseModel):
    comment: Optional[str] = ""


@router.post("/requests/{trip_id}/submit")
async def submit_request(trip_id: str, body: NoteIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not _can(doc, actor, caps, s)["submit"]:
        raise HTTPException(status_code=403, detail="Only the requester can submit a draft / sent-back request")
    await _submit(doc, actor, s)
    await _save(doc)
    await audit(actor, "submitted", doc)
    tn.kick(tn.on_submitted(doc, actor, s))
    return await _public(doc, actor, caps, s)


@router.post("/requests/{trip_id}/withdraw")
async def withdraw_request(trip_id: str, body: NoteIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not _can(doc, actor, caps, s)["withdraw"]:
        raise HTTPException(status_code=403, detail="Only the requester can withdraw while the request is awaiting approval")
    doc["status"] = "cancelled"
    doc["cancelled"] = {"by": _who(actor), "at": _now(), "reason": (body.comment or "").strip() or "Withdrawn by the requester"}
    doc["stage_since"] = _now()
    doc["history"].append(_hist(actor, "withdrawn", body.comment or ""))
    await _save(doc)
    await audit(actor, "withdrawn", doc, body.comment or "")
    tn.kick(tn.on_status(doc, actor, s, "withdrawn", body.comment or ""))
    return await _public(doc, actor, caps, s)


class DecideIn(BaseModel):
    action: str
    comment: Optional[str] = ""
    traveler: Optional[str] = None  # not `employee_id` — the identity guard would block managers acting on a colleague


def _need_comment(action: str, comment: str):
    if action in ("reject", "send_back", "remove") and len((comment or "").strip()) < 3:
        raise HTTPException(status_code=400, detail="A comment is required when you reject, send back or remove a traveler")


@router.post("/requests/{trip_id}/lines/{eid}/decide")
async def decide_line(trip_id: str, eid: str, body: DecideIn, request: Request):
    """Line-manager decision on ONE traveler: approve · reject (removes that traveler) · remove · send_back (whole request)."""
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if doc["status"] != "pending_line_manager":
        raise HTTPException(status_code=400, detail="This request is not waiting for a line manager")
    line = next((t for t in _active_lines(doc) if t["employee_id"] == eid), None)
    if not line or line["status"] != "pending":
        raise HTTPException(status_code=400, detail="This traveler is not waiting for your approval")
    if not _can_act_for(actor, caps, line.get("approver_ids") or [], s):
        raise HTTPException(status_code=403, detail="You are not this traveler's line manager")
    action = body.action
    if action not in ("approve", "reject", "remove", "send_back"):
        raise HTTPException(status_code=400, detail="Unknown action")
    _need_comment(action, body.comment or "")
    now = _now()
    decision = {"by": _who(actor), "at": now, "action": action, "comment": (body.comment or "").strip()}
    if action == "send_back":
        doc["status"] = "sent_back"
        doc["stage_since"] = now
        doc["approvals"].append({"stage": "line_manager", "traveler": eid, **decision})
        doc["history"].append(_hist(actor, "sent_back", f"{line['name']} · {body.comment}"))
        await _save(doc)
        await audit(actor, "sent_back", doc, body.comment or "")
        tn.kick(tn.on_status(doc, actor, s, "sent_back", body.comment or ""))
        return await _public(doc, actor, caps, s)
    line["decision"] = decision
    line.setdefault("decisions", []).append(decision)
    if action == "approve":
        # pt.362 — mark this step done and move to the next approver in the chain (store director / HOD), if any
        chain = line.get("chain") or []
        cur = next((c for c in chain if c["status"] == "pending"), None)
        if cur:
            cur.update({"status": "approved", "by": _who(actor), "at": now})
        nxt = next((c for c in chain if c["status"] == "pending"), None)
        if nxt:
            nxt["since"] = now  # pt.363 — the next approver's clock starts now (per-step SLA + reminders)
            line["approver_ids"] = [nxt["employee_id"]]
            doc["history"].append(_hist(actor, "line_approved", f"{line['name']} · {cur['label'] if cur else 'line manager'} approved → waiting for {nxt['label'].lower()}"))
            tn.kick(tn.on_line_step(doc, line, nxt, actor, s))
        else:
            line["status"] = "approved"
            doc["history"].append(_hist(actor, "line_approved", line["name"]))
    else:
        line["status"] = "removed"
        doc["history"].append(_hist(actor, "traveler_removed", f"{line['name']} · {body.comment}"))
        tn.kick(tn.on_traveler_removed(doc, line, actor, s, body.comment or ""))
    doc["approvals"].append({"stage": "line_manager", "traveler": eid, **decision})
    await _advance_after_lines(doc, actor, s)
    await _save(doc)
    await audit(actor, f"line_{action}", doc, f"{line['name']} · {body.comment or ''}".strip(" ·"))
    return await _public(doc, actor, caps, s)


async def _advance_after_lines(doc: dict, actor: dict, s: dict):
    from routes import travel_notify as tn
    active = _active_lines(doc)
    now = _now()
    if not active:
        doc["status"] = "rejected"
        doc["stage_since"] = now
        doc["history"].append(_hist(actor, "rejected", "every traveler was removed"))
        tn.kick(tn.on_status(doc, actor, s, "rejected", "every traveler was removed"))
        return
    if any(t["status"] == "pending" for t in active):
        return
    req = str(doc["requested_by"]["employee_id"])
    if doc.get("travel_mode") == "ground" and any(t.get("chain") for t in active):
        # pt.364 — local travel: manager → store director / HOD is the whole approval; no Operations Head, no desk
        doc["status"] = "approved"
        doc["history"].append(_hist(actor, "ground_approved", "line approvals complete — travel at own cost and claim the fares with receipts"))
        tn.kick(tn.on_status(doc, actor, s, "ground_approved"))
    elif req in s["operations_head_ids"]:
        doc["status"] = "with_travel_desk"
        doc["approvals"].append({"stage": "operations_head", "by": doc["requested_by"], "at": now, "action": "approve", "comment": "Raised by the Operations Head", "auto": True})
        doc["history"].append(_hist(actor, "approved", "Operations Head step skipped — raised by the Operations Head"))
        tn.kick(tn.on_status(doc, actor, s, "to_desk"))
        await _auto_balance(doc, s)
    else:
        doc["status"] = "pending_operations_head"
        doc["history"].append(_hist(actor, "to_operations_head", "all line managers approved"))
        tn.kick(tn.on_status(doc, actor, s, "ops_needed"))
    doc["stage_since"] = now


@router.post("/requests/{trip_id}/decide")
async def decide_request(trip_id: str, body: DecideIn, request: Request):
    """Operations Head decision — first approval (→ travel desk) or the re-approval of an over-limit / over-policy selection."""
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if doc["status"] not in ("pending_operations_head", "pending_reapproval"):
        raise HTTPException(status_code=400, detail="This request is not waiting for the Operations Head")
    if not _can_act_for(actor, caps, s["operations_head_ids"], s):
        raise HTTPException(status_code=403, detail="Only the Operations Head (or a delegate) can decide this step")
    action = body.action
    if action not in ("approve", "reject", "send_back"):
        raise HTTPException(status_code=400, detail="Unknown action")
    _need_comment(action, body.comment or "")
    now = _now()
    rec = {"stage": "operations_head" if doc["status"] == "pending_operations_head" else "reapproval", "by": _who(actor), "at": now, "action": action, "comment": (body.comment or "").strip()}
    doc["approvals"].append(rec)
    doc["stage_since"] = now
    if doc["status"] == "pending_operations_head":
        if action == "approve" and doc.get("travel_mode") == "ground":
            doc["status"] = "approved"
            doc["history"].append(_hist(actor, "approved", body.comment or "local travel — claim the fares with receipts"))
            tn.kick(tn.on_status(doc, actor, s, "ground_approved", body.comment or ""))
        elif action == "approve":
            doc["status"] = "with_travel_desk"
            doc["history"].append(_hist(actor, "approved", body.comment or ""))
            tn.kick(tn.on_status(doc, actor, s, "to_desk", body.comment or ""))
            await _auto_balance(doc, s)
        elif action == "reject":
            doc["status"] = "rejected"
            doc["history"].append(_hist(actor, "rejected", body.comment or ""))
            tn.kick(tn.on_status(doc, actor, s, "rejected", body.comment or ""))
        else:
            doc["status"] = "sent_back"
            doc["history"].append(_hist(actor, "sent_back", body.comment or ""))
            tn.kick(tn.on_status(doc, actor, s, "sent_back", body.comment or ""))
    else:
        if action == "approve":
            doc["status"] = "option_selected"
            doc["selection"]["reapproved"] = rec
            doc["history"].append(_hist(actor, "reapproved", body.comment or ""))
            tn.kick(tn.on_status(doc, actor, s, "selection_approved", body.comment or ""))
        else:
            doc["status"] = "options_sent"
            doc["selection_rejected"] = {**rec, "selection": doc.get("selection")}
            doc["selection"] = None
            doc["history"].append(_hist(actor, "selection_declined", body.comment or ""))
            tn.kick(tn.on_status(doc, actor, s, "selection_declined", body.comment or ""))
    await _save(doc)
    await audit(actor, f"ops_{action}", doc, body.comment or "")
    return await _public(doc, actor, caps, s)


@router.post("/requests/{trip_id}/remove-traveler")
async def remove_traveler(trip_id: str, body: DecideIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    c = _can(doc, actor, caps, s)
    line = next((t for t in _active_lines(doc) if t["employee_id"] == str(body.traveler or "")), None)
    if not line:
        raise HTTPException(status_code=404, detail="Traveler not on this request")
    allowed = c["decide_ops"] or body.traveler in c["decide_lines"] or ((str(actor["employee_id"]) == doc["requested_by"]["employee_id"] or caps["admin"]) and doc["status"] in APPROVAL_STAGES[:2] + EDITABLE)
    if not allowed or len(_active_lines(doc)) < 2:
        raise HTTPException(status_code=403, detail="You cannot remove this traveler here (an approver or the requester can, while at least one traveler remains)")
    _need_comment("remove", body.comment or "")
    line["status"] = "removed"
    line["decision"] = {"by": _who(actor), "at": _now(), "action": "remove", "comment": (body.comment or "").strip()}
    doc["history"].append(_hist(actor, "traveler_removed", f"{line['name']} · {body.comment}"))
    doc["request_type"] = "group" if len(_active_lines(doc)) > 1 else "individual"
    tn.kick(tn.on_traveler_removed(doc, line, actor, s, body.comment or ""))
    if doc["status"] == "pending_line_manager":
        await _advance_after_lines(doc, actor, s)
    await _save(doc)
    await audit(actor, "traveler_removed", doc, f"{line['name']} · {body.comment or ''}")
    return await _public(doc, actor, caps, s)


@router.post("/requests/{trip_id}/lines/{eid}/confirm")
async def confirm_line(trip_id: str, eid: str, body: ProfileIn, request: Request):
    """The traveler (or the desk / admin on their behalf) confirms or corrects the passport block on this trip; saved to the profile too."""
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if eid not in _can(doc, actor, caps, s)["confirm_lines"]:
        raise HTTPException(status_code=403, detail="Only the traveler, the travel desk or admins can confirm these details")
    line = next((t for t in _active_lines(doc) if t["employee_id"] == eid), None)
    if not line:
        raise HTTPException(status_code=404, detail="Traveler not on this request")
    enc = _merge_profile(line.get("profile") or {}, body.model_dump())
    line["profile"] = enc
    line["missing"] = _missing(enc)
    line["passport_warning"] = _passport_warning(_dec_profile(enc), doc.get("depart_date"), s)
    line["confirmed"] = True
    line["confirmed_at"] = _now()
    line["confirmed_by"] = _who(actor)
    await _save_profile(eid, enc, actor)
    doc["history"].append(_hist(actor, "details_confirmed", line["name"]))
    await _save(doc)
    await audit(actor, "details_confirmed", doc, line["name"])
    return await _public(doc, actor, caps, s)


@router.get("/audit")
async def audit_log(request: Request, trip_id: Optional[str] = None, limit: int = 200):
    actor, s, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head, Accounts or admins can read the audit trail")
    filt = {"trip_id": trip_id} if trip_id else {}
    rows = await db[AUDIT].find(filt, {"_id": 0}).sort("at", -1).to_list(max(1, min(limit, 1000)))
    return {"audit": rows}
