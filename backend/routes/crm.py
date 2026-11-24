"""CRM (Customer Relationship Management) Module for Nishka One"""
from fastapi import APIRouter, HTTPException, Query, UploadFile, File, Form, Request
from fastapi.responses import Response
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from pydantic import BaseModel
from helpers.branch_scope import normalize_branch
from database import db
import re
import io
import uuid
import logging
from pymongo import UpdateOne

router = APIRouter(prefix="/api/crm", tags=["CRM"])

from helpers.module_scope import resolve_module_scope, build_scope_filter
from helpers.crm_schema import (
    LEAD_STAGES, LEAD_SOURCES, WON_STAGE, TERMINAL_STAGES, OPEN_STAGES,
    STORE_STAGES, STAGE_LABELS, STORE_STAGE_LABELS,
    DEFAULT_SCORE_WEIGHTS, DEFAULT_SCORE_CUTOFFS, DEFAULT_STORE_IDLE_DAYS,
    compute_lead_score, normalize_qualification, crm_config_payload,
)

# Collections
CONTACTS_COL = "crm_contacts"
LEADS_COL = "crm_leads"
ACTIVITIES_COL = "crm_activities"
PIPELINES_COL = "crm_pipelines"
ATTACHMENTS_COL = "crm_attachments"
SETTINGS_COL = "crm_settings"
SALES_COL = "sales_data"
SALES_INVOICES_COL = "sales_invoices"
TIER_EVENTS_COL = "crm_tier_events"

LEAD_PRIORITIES = ["hot", "warm", "cold"]
ACTIVITY_TYPES = ["call", "meeting", "email", "whatsapp", "follow_up", "site_visit", "demo", "other"]
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB per design photo

# pt230 — slim projections for the occasion/wishing reads. Pulling the full
# contact doc (heavy `wished`/`call_attempts` history + address/notes/tags)
# made /occasions ~4.6s for only ~240 rows; projecting just the fields the
# builders use cuts it to ~1.4s.
_OCCASION_PROJECTION = {
    "_id": 0, "contact_id": 1, "name": 1, "phone": 1, "email": 1, "country": 1,
    "city": 1, "branch": 1, "nationality": 1, "dob": 1, "special_day": 1,
    "vip_tier": 1, "total_value": 1, "total_purchases": 1, "dob_md": 1,
    "special_day_md": 1, "wished": 1, "call_attempts": 1,
}
_WISHING_PROJECTION = {
    "_id": 0, "contact_id": 1, "name": 1, "phone": 1, "branch": 1,
    "vip_tier": 1, "dob_md": 1, "special_day_md": 1, "wished": 1,
}


async def ensure_crm_indexes():
    """Indexes for the occasion/wishing queries (dob_md / special_day_md scans)."""
    try:
        await db[CONTACTS_COL].create_index("dob_md", name="dob_md_idx", background=True)
        await db[CONTACTS_COL].create_index("special_day_md", name="special_day_md_idx", background=True)
        await db[CONTACTS_COL].create_index([("vip_tier", 1), ("dob_md", 1)], name="vip_dob_idx", background=True)
        await db[CONTACTS_COL].create_index([("vip_tier", 1), ("special_day_md", 1)], name="vip_special_idx", background=True)
    except Exception:
        pass


DEFAULT_WISH_TEMPLATES = {
    "birthday": "Dear {name}, warmest birthday wishes from all of us at Nishka Jewellery! 🎉 May your day sparkle as bright as you do. We'd love to welcome you to the store for a special treat.",
    "anniversary": "Dear {name}, happy anniversary from Nishka Jewellery! 💛 Wishing you many more years of togetherness — come celebrate with something special from us.",
    # Warmer "priority" lines auto-applied for our most valued (VIP & Elite) customers.
    "birthday_priority": "Dear {name}, a very happy birthday from your family at Nishka Jewellery! 🎉✨ As one of our most cherished customers, we've reserved a little something special just for you. Do visit us — we'd be delighted to celebrate your day in style.",
    "anniversary_priority": "Dear {name}, heartfelt anniversary wishes from all of us at Nishka Jewellery! 💛✨ It's an honour to be part of your journey. As one of our most valued customers, we'd love to help you mark this milestone with something truly special.",
}

# VIP tiers by lifetime purchase value (AED). Highest matching tier wins.
DEFAULT_VIP_TIERS = [
    {"label": "VIP", "min_value": 25000},
    {"label": "Elite", "min_value": 50000},
]

# How close (AED) a customer must be to the next VIP tier to surface as a
# "spend milestone" nudge (admin-tunable).
DEFAULT_MILESTONE_GAP = 5000

# Editable WhatsApp offer message for the VIP outreach queue ({name} = first name).
DEFAULT_OFFER_TEMPLATE = (
    "Dear {name}, as one of our most valued customers at Nishka Jewellery we'd love to "
    "share an exclusive offer with you. Please visit us — we have something special reserved just for you. 💛"
)


def _vip_tier_for(value, tiers):
    """Return the highest tier label a spend value qualifies for, else ''."""
    best = ""
    best_min = -1
    for t in (tiers or []):
        mv = t.get("min_value") or 0
        if value >= mv and mv >= best_min:
            best, best_min = (t.get("label") or ""), mv
    return best


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def _uae_now():
    return datetime.now(timezone.utc) + timedelta(hours=4)


def _uae_month():
    n = _uae_now()
    return f"{n.year}-{n.month:02d}"


def _tier_rank(label, tiers):
    """Rank of a tier label within tiers (ascending by min_value). '' = -1."""
    if not label:
        return -1
    ordered = sorted((tiers or []), key=lambda x: x.get("min_value") or 0)
    for i, t in enumerate(ordered):
        if (t.get("label") or "") == label:
            return i
    return -1


def _history_entry(from_stage, to_stage, by, by_name, reason=""):
    return {
        "from_stage": from_stage,
        "to_stage": to_stage,
        "from_label": STAGE_LABELS.get(from_stage, from_stage),
        "to_label": STAGE_LABELS.get(to_stage, to_stage),
        "changed_by": by or "",
        "changed_by_name": by_name or "",
        "changed_at": _now_iso(),
        "reason": reason or "",
    }


async def get_crm_settings() -> dict:
    """Admin-tunable CRM config (score weights, score cutoffs, per-step idle days,
    daily-digest schedule). Falls back to defaults when unset."""
    doc = await db[SETTINGS_COL].find_one({"_id": "crm_settings"}) or {}
    return {
        "score_weights": {**DEFAULT_SCORE_WEIGHTS, **(doc.get("score_weights") or {})},
        "score_cutoffs": {**DEFAULT_SCORE_CUTOFFS, **(doc.get("score_cutoffs") or {})},
        "store_idle_days": {**DEFAULT_STORE_IDLE_DAYS, **(doc.get("store_idle_days") or {})},
        "store_idle_digest": {"enabled": True, "hour_uae": 9, **(doc.get("store_idle_digest") or {})},
        "wishing_report": {"enabled": True, "hour_uae": 21, **(doc.get("wishing_report") or {})},
        "wisher_nudge": {"enabled": True, "hour_uae": 16, **(doc.get("wisher_nudge") or {})},
        "wisher_escalation": {"enabled": True, "hour_uae": 18, **(doc.get("wisher_escalation") or {})},
        "wish_templates": {**DEFAULT_WISH_TEMPLATES, **(doc.get("wish_templates") or {})},
        "vip_tiers": doc.get("vip_tiers") or DEFAULT_VIP_TIERS,
        "milestone_gap": doc["milestone_gap"] if isinstance(doc.get("milestone_gap"), (int, float)) else DEFAULT_MILESTONE_GAP,
        "offer_template": doc.get("offer_template") or DEFAULT_OFFER_TEMPLATE,
    }


async def _require_admin(employee_id: str):
    if not employee_id:
        raise HTTPException(status_code=403, detail="Admin access required")
    user = await db["users"].find_one({"employee_id": str(employee_id)}, {"_id": 0, "is_admin": 1, "role": 1})
    if not user or not (user.get("is_admin") or str(user.get("role", "")).lower() in ("superadmin", "admin")):
        raise HTTPException(status_code=403, detail="Only admins can change CRM settings")
    return user


# pt.149 — CRM access level. Store directors / heads / CRM incharges / admins get
# the FULL CRM (Dashboard, Leads, Contacts directory, Occasions). CRM executives
# and managers get a WISHING-ONLY view (birthday/anniversary wishes for their
# store — no browsing the customer directory or lead pipeline). An admin can
# force either level per user via `crm_access_override` (Permission Center).
CRM_FULL_ACCESS_ROLES = {"superadmin", "admin", "coo", "md", "chairman", "ceo",
                         "hr", "director", "cluster_director", "zonal_director"}


async def resolve_crm_access(employee_id: str) -> str:
    """Return 'full' or 'wishing' for a CRM user."""
    if not employee_id:
        return "full"
    u = await db["users"].find_one(
        {"employee_id": str(employee_id)},
        {"_id": 0, "role": 1, "is_admin": 1, "crm_view_all": 1,
         "can_view_all_branches": 1, "crm_access_override": 1},
    )
    if not u:
        return "wishing"
    ov = str(u.get("crm_access_override") or "").lower()
    if ov in ("full", "wishing"):
        return ov
    role = str(u.get("role") or "").lower()
    if (u.get("is_admin") or u.get("crm_view_all") or u.get("can_view_all_branches")
            or role in CRM_FULL_ACCESS_ROLES):
        return "full"
    return "wishing"


@router.get("/access")
async def crm_access(employee_id: str = Query(None)):
    """Which CRM areas the caller may see — drives tab gating on both frontends.
    pt.395 — a STORE HEAD gets Contacts (filtered, view-only) + Occasions only."""
    lvl = await resolve_crm_access(employee_id)
    full = lvl == "full"
    from helpers.customer_access import can_upload_customer_data, store_head_branches
    sh = await store_head_branches(employee_id or "")
    store_head = sh is not None
    u = await db["users"].find_one({"employee_id": str(employee_id or "")}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1}) or {}
    return {"access_level": lvl, "wishing_only": not full,
            "can_see_dashboard": full and not store_head, "can_see_leads": full and not store_head,
            "can_see_contacts": full, "can_see_occasions": True,
            "store_head": store_head, "store_branches": sorted(sh) if sh else [],
            "filter_required": store_head, "can_manage_contacts": full and not store_head,
            "can_upload": await can_upload_customer_data(u)}


def _token_eid(request: Optional[Request], fallback: str = "") -> str:
    """pt.395 — the signed-in user from the session token; query/body identity params are NOT trusted for gates."""
    from helpers.session_auth import current_actor as _ca
    return str((_ca(request) if request is not None else {}).get("employee_id") or fallback or "")


async def _deny_store_head(employee_id: str, what: str = "change customer data"):
    from helpers.customer_access import is_store_head
    if employee_id and await is_store_head(employee_id):
        raise HTTPException(status_code=403, detail=f"Store heads have view-only customer access — you cannot {what}")


async def _require_uploader(employee_id: str, what: str):
    from helpers.customer_access import can_upload_customer_data
    u = await db["users"].find_one({"employee_id": str(employee_id or "")}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1}) or {}
    if not await can_upload_customer_data(u):
        raise HTTPException(status_code=403, detail=f"Only the customer-data uploaders (head office) can {what} — ask an admin to add you")


# ========== CUSTOMER DIRECTORY helpers (import dedupe + occasion reminders) ==========

def _norm_phone(p) -> str:
    """Digits only, keep the last 9 so numbers match across +country-code variants."""
    d = re.sub(r"\D", "", str(p or ""))
    return d[-9:] if len(d) >= 9 else d


def _clean_phone(raw) -> str:
    """Normalize a messy source phone (e.g. 'United Arab Emirates561658652',
    '0501234567', '971...', '9710 56…', Indian '9876543210') into '+<digits>'.
    Strips any text, drops a UAE trunk 0 (also the stray 0 after 971), prepends
    971 for bare 9-digit UAE mobiles and 91 for bare 10-digit Indian mobiles
    (6–9 start), and returns '' when no usable number (9-15 digits) remains."""
    d = re.sub(r"\D", "", str(raw or ""))
    if not d:
        return ""
    if d.startswith("00"):
        d = d[2:]
    if len(d) == 13 and d.startswith("9710"):
        d = "971" + d[4:]                # '+971 0 5x xxx xxxx' → drop the trunk 0
    if len(d) == 11 and d.startswith("0") and d[1] in "6789":
        d = d[1:]                        # Indian mobile written with trunk 0 → 10 digits
    if len(d) == 10 and d.startswith("0"):
        d = d[1:]                        # drop UAE trunk 0 → 9 digits
    if len(d) == 9 and d.startswith("5"):
        d = "971" + d                    # bare UAE mobile → add country code
    elif len(d) == 10 and d[0] in "6789":
        d = "91" + d                     # bare Indian mobile → add country code
    if len(d) < 9 or len(d) > 15:
        return ""                        # unrecoverable / junk
    return "+" + d


def _name_key(name) -> str:
    """Loose name key for the no-phone fallback match: upper-case, titles and punctuation removed, single spaces."""
    s = re.sub(r"[^A-Z0-9 ]+", " ", str(name or "").upper())
    parts = [p for p in s.split() if p not in {"MR", "MRS", "MS", "MISS", "DR", "SHRI", "SMT", "M/S"}]
    return " ".join(parts)


_BRANCH_FOLD = (("MUSSAFAH", "MUSAFFAH"), ("MEENABAZAAR", "MEENABAZAR"), ("ALQUOZ", "QUOZ"), ("HAMDANSTREET", "HAMDAN"), ("SAFARIMALL", "SAFARI"))


def _branch_compact(s) -> str:
    """Letters/digits only + common spelling folds, so 'Silver - Musaffah' == 'SILVER-MUSSAFAH'."""
    c = re.sub(r"[^A-Z0-9]", "", str(s or "").upper())
    for a, b in _BRANCH_FOLD:
        c = c.replace(a, b)
    return c


_DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y",
                 "%m/%d/%Y", "%d-%b-%Y", "%d %b %Y", "%d.%m.%Y", "%Y/%m/%d", "%b %d %Y", "%B %d %Y"]


def _parse_date_any(val):
    """Return (iso_date_or_raw, 'MM-DD' or ''). UAE format DD/MM/YYYY is preferred."""
    if val is None:
        return "", ""
    s = str(val).strip()
    if not s or s.lower() in ("none", "nan", "-", "0"):
        return "", ""
    if " " in s and ":" in s:  # datetime string from openpyxl date cells
        s = s.split(" ")[0]
    for f in _DATE_FORMATS:
        try:
            d = datetime.strptime(s, f)
            return d.date().isoformat(), f"{d.month:02d}-{d.day:02d}"
        except ValueError:
            continue
    try:  # excel serial date
        n = float(s)
        if 1 < n < 60000:
            d = datetime(1899, 12, 30) + timedelta(days=int(n))
            return d.date().isoformat(), f"{d.month:02d}-{d.day:02d}"
    except (ValueError, TypeError):
        pass
    return s, ""


def _contact_fields_from(data: dict) -> dict:
    """Map/normalize the rich customer fields (shared by create + import)."""
    dob_iso, dob_md = _parse_date_any(data.get("dob"))
    sd_iso, sd_md = _parse_date_any(data.get("special_day"))
    # Many ERP exports duplicate the DOB into the "Special Day" column — treat a
    # special day as an anniversary ONLY when it actually differs from the DOB.
    if sd_iso and dob_iso and sd_iso == dob_iso:
        sd_iso, sd_md = "", ""
    phone = _clean_phone(data.get("phone"))
    return {
        "first_name": str(data.get("first_name") or "").strip(),
        "last_name": str(data.get("last_name") or "").strip(),
        "phone": phone,
        "phone_norm": _norm_phone(phone),
        "email": str(data.get("email") or "").strip(),
        "dob": dob_iso, "dob_md": dob_md,
        "special_day": sd_iso, "special_day_md": sd_md,
        "country": str(data.get("country") or "").strip(),
        "city": str(data.get("city") or "").strip(),
        "state": str(data.get("state") or "").strip(),
        "nationality": str(data.get("nationality") or "").strip(),
        "customer_type": str(data.get("customer_type") or "").strip(),
        "identity_no": str(data.get("identity_no") or "").strip(),
        "national_id": str(data.get("national_id") or "").strip(),
        "trade_no": str(data.get("trade_no") or "").strip(),
        "nominee": str(data.get("nominee") or "").strip(),
        "address": str(data.get("address") or data.get("billing_address") or "").strip(),
        "gender": _gender_of(data.get("gender") or data.get("sex") or data.get("title"), data.get("name")),
    }


def _gender_of(raw, name=None) -> str:
    """'M' / 'Male' / 'F' / 'Mrs' … → 'Male' | 'Female' | '' — also reads a MR / MRS / MS / MISS prefix in the name."""
    t = re.sub(r"[^A-Z]", "", str(raw or "").upper())
    if t in ("M", "MALE", "MR", "MAN", "BOY", "GENT", "GENTS", "HE"):
        return "Male"
    if t in ("F", "FEMALE", "MRS", "MS", "MISS", "WOMAN", "LADY", "LADIES", "SHE", "MADAM"):
        return "Female"
    m = re.match(r"^\s*(MR|MRS|MS|MISS|MADAM)\b\.?", str(name or "").upper())
    if m:
        return "Male" if m.group(1) == "MR" else "Female"
    return ""


async def _find_duplicate_contact(phone_norm: str, identity_no: str, national_id: str):
    """A repeated customer = same phone OR same Identity/National ID."""
    ors = []
    if phone_norm:
        ors.append({"phone_norm": phone_norm})
    if identity_no:
        ors.append({"identity_no": identity_no})
    if national_id:
        ors.append({"national_id": national_id})
    if not ors:
        return None
    return await db[CONTACTS_COL].find_one({"$or": ors}, {"_id": 0, "contact_id": 1, "name": 1})


async def get_store_idle_leads(scope_match: dict = None) -> dict:
    """Transferred leads stuck at a store step longer than its per-step threshold.
    Used by the in-app nudge panel (scoped) and the daily digest (unscoped)."""
    settings = await get_crm_settings()
    idle_days = settings["store_idle_days"]
    now_dt = datetime.now(timezone.utc)
    base = {"transfer.transferred": True, "stage": {"$nin": TERMINAL_STAGES}, "store_stage": {"$in": STORE_STAGES}}
    if scope_match:
        base = {"$and": [base, scope_match]}
    leads = await db[LEADS_COL].find(base, {"_id": 0}).to_list(1000)
    out = []
    for lead in leads:
        ss = lead.get("store_stage")
        ref = lead.get("store_stage_at") or (lead.get("transfer") or {}).get("transferred_at") or lead.get("updated_at")
        try:
            ref_dt = datetime.fromisoformat(str(ref).replace("Z", "+00:00"))
            if ref_dt.tzinfo is None:
                ref_dt = ref_dt.replace(tzinfo=timezone.utc)
            idle = (now_dt - ref_dt).days
        except Exception:
            idle = 0
        threshold = int(idle_days.get(ss, 3))
        if idle >= threshold:
            lead["idle_days"] = idle
            lead["idle_threshold"] = threshold
            lead["escalation_threshold"] = threshold * 2
            lead["escalated"] = idle >= threshold * 2
            lead["store_stage_label"] = STORE_STAGE_LABELS.get(ss, ss)
            out.append(lead)
    out.sort(key=lambda l: (l.get("escalated", False), l["idle_days"] - l["idle_threshold"]), reverse=True)
    return {"leads": out, "total": len(out), "escalated": sum(1 for l in out if l.get("escalated")), "thresholds": idle_days}

# Validation helpers
NAME_REGEX = re.compile(r'^[A-Za-z\s\.\,\-\']+$')
PHONE_REGEX = re.compile(r'^\+\d{1,4}\d{6,14}$')

def validate_name(name: str, field: str = "Name"):
    if not name or not name.strip():
        raise HTTPException(status_code=400, detail=f"{field} is required")
    cleaned = name.strip()
    if not NAME_REGEX.match(cleaned):
        raise HTTPException(status_code=400, detail=f"{field} must contain only letters, spaces, and basic punctuation (no numbers)")
    return cleaned

def validate_phone(phone: str):
    if not phone:
        return ""
    cleaned = phone.strip().replace(" ", "")
    if not cleaned.startswith("+"):
        cleaned = "+971" + cleaned.lstrip("0")
    if not PHONE_REGEX.match(cleaned):
        raise HTTPException(status_code=400, detail="Phone must be a valid number with country code (e.g. +971501234567)")
    return cleaned

def validate_numeric(value, field: str = "Value"):
    if value is None or value == "":
        return 0
    try:
        return float(value)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail=f"{field} must be a number")


# ========== CONTACTS ==========

@router.get("/contacts")
async def list_contacts(
    branch: str = Query(None),
    country: str = Query(None),
    gender: str = Query(None),
    search: str = Query(None),
    occasion: str = Query(None),
    segment: str = Query(None),
    sort: str = Query("recent"),
    employee_id: str = Query(None),
    export: bool = Query(False),
    skip: int = 0,
    limit: int = 50
):
    # pt.149 privacy — wishing-only users (CRM executives / managers) cannot
    # browse the customer directory; they use the Occasions view instead.
    if await resolve_crm_access(employee_id) != "full":
        raise HTTPException(status_code=403, detail="Contact directory is limited to store directors and CRM heads")
    query = {}
    if branch:
        query["branch"] = branch.upper()
    and_parts = []
    if country:
        # pt.415 — "country-wise": the Country column, or the Nationality when the country is blank
        and_parts.append({"$or": [{"country": {"$regex": f"^{re.escape(country)}$", "$options": "i"}},
                                  {"country": {"$in": ["", None]}, "nationality": {"$regex": f"^{re.escape(country)}$", "$options": "i"}}]})
    if gender:
        and_parts.append({"gender": {"$in": ["", None]}} if gender.lower() == "unknown" else {"gender": {"$regex": f"^{re.escape(gender)}$", "$options": "i"}})
    if search:
        and_parts.append({"$or": [
            {"name": {"$regex": search, "$options": "i"}},
            {"phone": {"$regex": search, "$options": "i"}},
            {"email": {"$regex": search, "$options": "i"}},
            {"identity_no": {"$regex": search, "$options": "i"}},
        ]})
    if occasion == "birthday":
        and_parts.append({"dob_md": {"$nin": ["", None]}})
    elif occasion == "anniversary":
        and_parts.append({"special_day_md": {"$nin": ["", None]}})
    elif occasion == "upcoming":
        _today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
        _mds = [f"{(_today + timedelta(days=i)).month:02d}-{(_today + timedelta(days=i)).day:02d}" for i in range(0, 8)]
        and_parts.append({"$or": [{"dob_md": {"$in": _mds}}, {"special_day_md": {"$in": _mds}}]})
    if segment == "vip":
        and_parts.append({"vip_tier": {"$nin": ["", None]}})
    elif segment == "unmatched":
        and_parts.append({"$or": [{"purchase_matched": False}, {"purchase_matched": {"$exists": False}}]})
    elif segment == "buyers":
        and_parts.append({"total_value": {"$gt": 0}})
    # Own / Store / All privacy — contacts are owned via created_by.
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"])
    if sf:
        and_parts.append(sf)
    if and_parts:
        query["$and"] = and_parts
    # pt.395 — a store head only ever sees a FILTERED list (search / occasion / segment / country)
    from helpers.customer_access import is_store_head
    filter_required = await is_store_head(employee_id or "") and not ((search or "").strip() or occasion or segment or country)
    total = await db[CONTACTS_COL].count_documents(query)
    if filter_required:
        return {"contacts": [], "total": total, "filter_required": True}
    sort_map = {"recent": ("updated_at", -1), "name": ("name", 1), "country": ("country", 1),
                "value": ("total_value", -1), "visits": ("total_purchases", -1)}
    sk, sd = sort_map.get(sort, ("updated_at", -1))
    # Stable tie-breaker on contact_id so skip-based paging never overlaps when
    # many rows share the same sort value (e.g. bulk imports set one updated_at).
    contacts = await db[CONTACTS_COL].find(query, {"_id": 0}).sort([(sk, sd), ("contact_id", 1)]).skip(skip).limit(limit).to_list(limit)
    if skip == 0 and scope == "branch":  # pt.396 — audit trail for store-level viewers (store heads + store-scoped CRM staff)
        from helpers.customer_access import is_store_head as _ish, log_customer_access
        _me = await db["users"].find_one({"employee_id": str(employee_id or "")}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1}) or {"employee_id": employee_id}
        log_customer_access(_me, "crm", "export" if export else "view", [branch.upper()] if branch else list(branches or []),
                            {"search": (search or "").strip(), "occasion": occasion, "segment": segment, "country": country, "sort": sort}, total if export else len(contacts), total, await _ish(employee_id or ""))
    return {"contacts": contacts, "total": total, "filter_required": False}


@router.get("/contacts-countries")
async def contacts_countries(employee_id: str = Query(None)):
    """Distinct country list (for the customer-directory filter)."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    countries = await db[CONTACTS_COL].distinct("country", sf)
    nats = await db[CONTACTS_COL].distinct("nationality", {**sf, "country": {"$in": ["", None]}})
    genders = await db[CONTACTS_COL].aggregate([{"$match": sf}, {"$group": {"_id": {"$ifNull": ["$gender", ""]}, "n": {"$sum": 1}}}]).to_list(10)
    return {"countries": sorted({c for c in countries + nats if c}), "genders": {(g["_id"] or "Unknown"): g["n"] for g in genders}}


@router.get("/import/template")
async def crm_import_template():
    """pt.415 — downloadable Excel template with the exact columns + sample rows (one combined all-stores sheet)."""
    from io import BytesIO
    from fastapi.responses import StreamingResponse
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook()
    ws = wb.active
    ws.title = "Customers"
    cols = ["Name", "Contact", "Email", "DOB", "Gender", "Nationality", "Identity No", "National ID", "Customer Type", "Address", "City", "Country", "Special Day", "Branch"]
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="C04365")
        c.alignment = Alignment(horizontal="center")
    ws.append(["AHMED AL MANSOORI", "+971501234567", "ahmed@example.com", "15/08/1985", "Male", "United Arab Emirates", "784-1985-1234567-1", "", "Individual", "Villa 12, Al Barsha", "Dubai", "United Arab Emirates", "", "BARSHA"])
    ws.append(["PRIYA NAIR", "9876543210", "priya@example.com", "02/01/1990", "Female", "India", "", "", "Individual", "", "Abu Dhabi", "United Arab Emirates", "20/11/2015", "HAMDAN"])
    ws.append(["FATIMA KHAN", "0559876543", "", "1992-05-30", "F", "Pakistan", "", "", "Individual", "", "Dubai", "", "", "KARAMA"])
    widths = [26, 16, 24, 12, 9, 22, 20, 14, 14, 24, 12, 22, 12, 14]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = w
    notes = wb.create_sheet("How to fill")
    for line in [
        "Nishka One — Customer upload template",
        "",
        "• One row per customer. Name and Contact are the key columns; the rest are optional.",
        "• Contact: 971… / 05x… / +971 are all fine → saved as +971…; a 10-digit Indian mobile (98765 43210) → +91…",
        "• DOB / Special Day: DD/MM/YYYY (or YYYY-MM-DD). Special Day = anniversary; leave blank if same as DOB.",
        "• Gender: Male / Female (or M / F). A MR / MRS / MS prefix in the Name also works.",
        "• Branch: KARAMA, BARSHA, HAMDAN, MUSAFFAH, SAFARI MALL, MEENA BAZAR, QUOZ … — needed only when you upload ONE file for all stores",
        "  (choose \"All stores — use the Branch column\" in the import). For a single-store upload the column may stay empty.",
        "• Repeat customers (same phone, ID, or same name + DOB) are merged — only new names are added. Nothing is removed.",
        "• Delete the sample rows before uploading.",
    ]:
        notes.append([line])
    notes.column_dimensions["A"].width = 120
    notes["A1"].font = Font(bold=True, size=13)
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="nishka_customer_upload_template.xlsx"'})


# ───────── pt.417 — Gender backfill: Name + Gender sheet (no full re-import) ─────────
def _simple_sheet_rows(content: bytes, filename: str, must_have: str = "name") -> List[dict]:
    """Rows as {lower-header: str}; the header is the first row that contains `must_have`."""
    import csv
    import openpyxl
    fn = (filename or "").lower()
    rows: List[dict] = []
    if fn.endswith(".xls"):
        raise HTTPException(status_code=400, detail="Old .xls files cannot be read — please save the sheet as .xlsx (or .csv)")

    def _is_header(cells: List[str]) -> bool:
        return any(c.lower() == must_have or c.lower().startswith(must_have + " ") or c.lower().endswith(" " + must_have) for c in cells)

    if fn.endswith(".xlsx"):
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        headers: List[str] = []
        for row in wb.active.iter_rows(values_only=True):
            cells = [str(c or "").strip() for c in row]
            if not headers:
                if _is_header(cells):
                    headers = [c.lower() for c in cells]
                continue
            if any(cells):
                rows.append({headers[j]: cells[j] for j in range(min(len(headers), len(cells))) if headers[j]})
        wb.close()
    elif fn.endswith(".csv"):
        headers = []
        for raw in csv.reader(io.StringIO(content.decode("utf-8-sig"))):
            cells = [str(c or "").strip() for c in raw]
            if not headers:
                if _is_header(cells):
                    headers = [c.lower() for c in cells]
                continue
            if any(cells):
                rows.append({headers[j]: cells[j] for j in range(min(len(headers), len(cells))) if headers[j]})
    else:
        raise HTTPException(status_code=400, detail="Unsupported file format. Use .xlsx or .csv")
    if not headers:
        raise HTTPException(status_code=400, detail=f"No header row with '{must_have.title()}' found in the sheet")
    return rows


async def _require_uploader_or_hr(employee_id: str, what: str):
    u = await db["users"].find_one({"employee_id": str(employee_id or "")}, {"_id": 0, "role": 1}) or {}
    if (u.get("role") or "").lower() == "hr":
        return
    await _require_uploader(employee_id, what)


@router.get("/import/gender-template")
async def crm_gender_template():
    from io import BytesIO
    from fastapi.responses import StreamingResponse
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Gender"
    ws.append(["Name", "Gender", "Contact (optional)", "Branch (optional)"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="C04365")
    ws.append(["AHMED AL MANSOORI", "Male", "+971501234567", ""])
    ws.append(["PRIYA NAIR", "Female", "", "HAMDAN"])
    ws.append(["FATIMA KHAN", "F", "", ""])
    for col, w in zip("ABCD", (30, 10, 20, 16)):
        ws.column_dimensions[col].width = w
    notes = wb.create_sheet("How to fill")
    for line in ["Name + Gender are enough. Gender: Male / Female (or M / F / Mr / Mrs / Ms).",
                 "Contact picks the exact customer when several share a name; Branch limits the match to one store.",
                 "Nothing else is changed — only the gender is written, so Mr / Ms greetings start working.", "Delete the sample rows before uploading."]:
        notes.append([line])
    notes.column_dimensions["A"].width = 110
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": 'attachment; filename="nishka_gender_sheet_template.xlsx"'})


@router.post("/import/gender")
async def crm_import_gender(request: Request, file: UploadFile = File(...), employee_id: str = Query(""), dry_run: bool = Query(True), apply_shared: bool = Query(True)):
    """Set `gender` on existing customers from a Name + Gender sheet. Match: Contact (phone) when given, else the
    exact name (optionally within Branch). Names shared by several customers are applied to all (`apply_shared`)
    or listed as ambiguous. Dry run by default — nothing else on the customer is touched."""
    actor = _token_eid(request, employee_id)
    await _require_uploader_or_hr(actor, "upload a gender sheet")
    content = await file.read()
    rows = _simple_sheet_rows(content, file.filename or "")
    if not rows:
        raise HTTPException(status_code=400, detail="No rows found — the sheet needs a header row with Name and Gender")

    def pick(row, *aliases):
        for a in aliases:
            for k, v in row.items():
                if (k == a or k.startswith(a + " ") or k.startswith(a + "(")) and str(v).strip():
                    return str(v).strip()
        return ""

    out = {"dry_run": dry_run, "apply_shared": apply_shared, "rows": len(rows), "updated": 0, "unchanged": 0, "not_found": 0, "invalid": 0, "ambiguous": [], "report": []}
    seen_amb = set()
    for row in rows:
        name = pick(row, "name", "customer name", "customer")
        gender = _gender_of(pick(row, "gender", "sex", "title", "salutation"), name)
        if not gender or not name:
            out["invalid"] += 1
            out["report"].append({"name": name, "gender": pick(row, "gender", "sex"), "status": "invalid"})
            continue
        phone = pick(row, "contact", "phone", "mobile")
        branch = pick(row, "branch", "store")
        pn = _norm_phone(_clean_phone(phone)) if phone else ""
        if phone and len(pn) < 7:  # junk like 'N/A', '-', '050' must never match the no-phone customers
            pn = ""
        q: dict = {"phone_norm": pn} if pn else {"name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}
        phone = pn
        if branch:
            q["branch"] = normalize_branch(branch)
        matches = await db[CONTACTS_COL].find(q, {"_id": 0, "contact_id": 1, "name": 1, "gender": 1, "branch": 1}).to_list(50)
        if not matches:
            out["not_found"] += 1
            out["report"].append({"name": name, "gender": gender, "status": "not found"})
            continue
        if len(matches) > 1 and not phone and not apply_shared:
            key = name.upper()
            if key not in seen_amb:
                seen_amb.add(key)
                out["ambiguous"].append({"name": name, "gender": gender, "count": len(matches), "stores": sorted({m.get("branch") or "" for m in matches})})
            out["report"].append({"name": name, "gender": gender, "status": f"ambiguous ({len(matches)} customers)"})
            continue
        ids = [m["contact_id"] for m in matches if (m.get("gender") or "") != gender]
        out["unchanged"] += len(matches) - len(ids)
        out["updated"] += len(ids)
        if ids and not dry_run:
            await db[CONTACTS_COL].update_many({"contact_id": {"$in": ids}}, {"$set": {"gender": gender, "gender_updated_at": datetime.now(timezone.utc).isoformat(), "gender_updated_by": actor}})
        out["report"].append({"name": name, "gender": gender, "status": ("updated" if ids else "unchanged") + (f" ×{len(matches)}" if len(matches) > 1 else ""), "stores": sorted({m.get("branch") or "" for m in matches})})
    out["report"] = out["report"][:400]
    if not dry_run:
        await db["crm_import_log"].insert_one({"kind": "gender_backfill", "by": actor, "at": datetime.now(timezone.utc).isoformat(), "rows": out["rows"], "updated": out["updated"], "not_found": out["not_found"], "ambiguous": len(out["ambiguous"]), "file": file.filename})
    return out


# ───────── pt.415 — Merge review: possible same customer (same name, different phone) ─────────
@router.get("/duplicates")
async def crm_duplicates(request: Request, employee_id: str = Query(""), branch: str = Query(None), limit: int = Query(150)):
    await _require_uploader(_token_eid(request, employee_id), "review possible duplicate customers")
    q: dict = {"name": {"$nin": ["", None]}}
    if branch:
        q["branch"] = normalize_branch(branch)
    # group server-side on the trimmed upper-case name (full Python scan of 15k docs took ~60 s)
    pipeline = [{"$match": q}, {"$group": {"_id": {"$toUpper": {"$trim": {"input": "$name"}}}, "n": {"$sum": 1}, "ids": {"$push": "$contact_id"}}},
                {"$match": {"n": {"$gt": 1}, "_id": {"$ne": ""}}}, {"$limit": 600}]
    dup_ids: list = []
    for g in await db[CONTACTS_COL].aggregate(pipeline).to_list(600):
        if len(g["_id"]) >= 6:
            dup_ids.extend(g["ids"])
    groups: dict = {}
    async for c in db[CONTACTS_COL].find({"contact_id": {"$in": dup_ids}}, {"_id": 0, "contact_id": 1, "name": 1, "phone": 1, "phone_norm": 1, "branch": 1, "dob": 1, "email": 1, "nationality": 1, "identity_no": 1,
                                                                                "total_value": 1, "total_purchases": 1, "last_purchase_date": 1, "created_at": 1, "not_same_as": 1, "gender": 1}):
        k = _name_key(c.get("name"))
        if len(k) >= 6:
            groups.setdefault(k, []).append(c)
    out = []
    for k, rows in groups.items():
        if len(rows) < 2:
            continue
        rows.sort(key=lambda r: (-(float(r.get("total_value") or 0)), r.get("created_at") or ""))
        keep = rows[0]
        others = [r for r in rows[1:] if r["contact_id"] not in set(keep.get("not_same_as") or []) and keep["contact_id"] not in set(r.get("not_same_as") or [])]
        if not others:
            continue
        phones = {r.get("phone_norm") for r in rows if r.get("phone_norm")}
        out.append({"key": k, "name": keep.get("name"), "different_phones": len(phones) > 1, "same_dob": bool(keep.get("dob")) and any(r.get("dob") == keep.get("dob") for r in others),
                    "suggested_keep": keep["contact_id"], "contacts": [keep] + others})
    out.sort(key=lambda g: (not g["same_dob"], -len(g["contacts"])))
    return {"groups": out[:limit], "total_groups": len(out)}


class MergeBody(BaseModel):
    employee_id: str
    keep_id: str
    merge_ids: List[str]


class DismissBody(BaseModel):
    employee_id: str
    contact_ids: List[str]


@router.post("/duplicates/merge")
async def crm_merge_contacts(request: Request, body: MergeBody):
    """Fold the other records into `keep_id`: blanks filled, purchases / totals combined, old phones kept as previous_phones;
    merged records are moved to `crm_contacts_merged` (recoverable), never silently deleted."""
    await _require_uploader(_token_eid(request, body.employee_id), "merge customers")
    keep = await db[CONTACTS_COL].find_one({"contact_id": body.keep_id}, {"_id": 0})
    if not keep:
        raise HTTPException(status_code=404, detail="Customer to keep not found")
    ids = [i for i in body.merge_ids if i != body.keep_id]
    others = await db[CONTACTS_COL].find({"contact_id": {"$in": ids}}, {"_id": 0}).to_list(50)
    if not others:
        raise HTTPException(status_code=404, detail="Nothing to merge")
    patch: dict = {}
    prev = list(keep.get("previous_phones") or [])
    for o in others:
        for k, v in o.items():
            if k in ("contact_id", "created_at", "_id", "previous_phones", "not_same_as"):
                continue
            if v not in ("", None, [], 0) and (keep.get(k) in ("", None, [], 0)) and k not in patch:
                patch[k] = v
        if o.get("phone") and o.get("phone_norm") != keep.get("phone_norm") and o["phone"] not in prev:
            prev.append(o["phone"])
    patch["total_value"] = round(sum(float(x.get("total_value") or 0) for x in [keep] + others), 2)
    patch["total_purchases"] = int(sum(int(x.get("total_purchases") or 0) for x in [keep] + others))
    lpd = [x.get("last_purchase_date") for x in [keep] + others if x.get("last_purchase_date")]
    if lpd:
        patch["last_purchase_date"] = max(lpd)
    patch["previous_phones"] = prev
    patch["merged_from"] = list(keep.get("merged_from") or []) + ids
    patch["updated_at"] = datetime.now(timezone.utc).isoformat()
    patch["merged_by"] = body.employee_id
    await db[CONTACTS_COL].update_one({"contact_id": body.keep_id}, {"$set": patch})
    now = datetime.now(timezone.utc).isoformat()
    for o in others:
        await db["crm_contacts_merged"].insert_one({**o, "merged_into": body.keep_id, "merged_at": now, "merged_by": body.employee_id})
    await db[CONTACTS_COL].delete_many({"contact_id": {"$in": ids}})
    for col in ("crm_followups", "crm_leads", "crm_purchases"):
        try:
            await db[col].update_many({"contact_id": {"$in": ids}}, {"$set": {"contact_id": body.keep_id}})
        except Exception:  # noqa: BLE001
            pass
    return {"merged": len(others), "keep_id": body.keep_id, "previous_phones": prev, "total_value": patch["total_value"]}


@router.post("/duplicates/dismiss")
async def crm_dismiss_duplicates(request: Request, body: DismissBody):
    """'Keep both' — remember these records are different people so the pair stops appearing."""
    await _require_uploader(_token_eid(request, body.employee_id), "review possible duplicate customers")
    ids = list(dict.fromkeys(body.contact_ids))
    if len(ids) < 2:
        raise HTTPException(status_code=400, detail="Pick at least two customers")
    for cid in ids:
        await db[CONTACTS_COL].update_one({"contact_id": cid}, {"$addToSet": {"not_same_as": {"$each": [x for x in ids if x != cid]}}})
    return {"dismissed": len(ids)}


@router.post("/contacts")
async def create_contact(request: Request, data: dict):
    await _deny_store_head(_token_eid(request, str(data.get("created_by") or "")), "add customers")
    name = validate_name(data.get("name", ""), "Name")
    phone = validate_phone(data.get("phone", "")) if data.get("phone") else ""

    extra = _contact_fields_from({**data, "phone": phone})
    # Reject repeated customers (same phone OR Identity/National ID).
    dupe = await _find_duplicate_contact(extra["phone_norm"], extra["identity_no"], extra["national_id"])
    if dupe:
        raise HTTPException(status_code=409, detail=f"Existing customer — already in the directory as '{dupe.get('name')}'")

    now = datetime.now(timezone.utc).isoformat()
    contact = {
        "contact_id": f"C-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "name": name.upper(),
        "category": data.get("category", "Individual"),
        "branch": data.get("branch", "").upper(),
        "notes": data.get("notes", ""),
        "tags": data.get("tags", []),
        "source_month": data.get("source_month", ""),
        "total_purchases": 0,
        "total_value": 0,
        "last_purchase_date": None,
        "created_by": data.get("created_by", ""),
        "created_at": now,
        "updated_at": now,
        **extra,
    }
    await db[CONTACTS_COL].insert_one(contact)
    contact.pop("_id", None)
    return contact


@router.put("/contacts/{contact_id}")
async def update_contact(request: Request, contact_id: str, data: dict):
    await _deny_store_head(_token_eid(request), "edit customers")
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    data.pop("_id", None)
    data.pop("contact_id", None)
    # Recompute derived fields when the executive edits DOB / anniversary / phone / IDs.
    if any(k in data for k in ("dob", "special_day", "phone", "first_name", "last_name",
                               "country", "city", "state", "nationality", "customer_type",
                               "identity_no", "national_id", "trade_no", "nominee", "billing_address")):
        existing = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0})
        if not existing:
            raise HTTPException(status_code=404, detail="Contact not found")
        merged = {**existing, **data}
        data.update(_contact_fields_from(merged))
    if "name" in data and data["name"]:
        data["name"] = str(data["name"]).upper()
    result = await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$set": data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Contact not found")
    updated = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0})
    return updated


@router.delete("/contacts/{contact_id}")
async def delete_contact(request: Request, contact_id: str):
    await _deny_store_head(_token_eid(request), "delete customers")
    result = await db[CONTACTS_COL].delete_one({"contact_id": contact_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Contact not found")
    return {"success": True}


@router.post("/contacts/clear")
async def clear_contacts(request: Request, data: dict):
    raise HTTPException(status_code=410, detail="Switched off for good (owner, 24/11/2026): nothing in Nishka One is ever deleted all together. Edit the records, or delete them one at a time.")   # pt.586
    """Bulk-clear the customer directory. Scoped to CRM managers/admins
    (all-access). Pass `branch` to wipe one store, or omit it + confirm
    'YES-CLEAR-ALL' to wipe everything. Uses POST (not DELETE) so it also works
    in the read-only preview. Returns the number deleted."""
    employee_id = str(data.get("employee_id") or data.get("created_by") or "")
    await _require_uploader(_token_eid(request, employee_id), "clear customers")  # pt.395 — gate on the token user
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    branch = str(data.get("branch") or "").strip().upper()
    if scope == "branch":
        # Store-scoped users may clear ONLY their assigned store(s).
        from helpers.branch_scope import normalize_branch
        allowed = {normalize_branch(b) for b in (branches or [])}
        if not branch:
            raise HTTPException(status_code=400, detail="Select your store to clear its customers")
        if normalize_branch(branch) not in allowed:
            raise HTTPException(status_code=403, detail="You can only clear your own store's customers")
        res = await db[CONTACTS_COL].delete_many({"branch": branch})
        return {"deleted": res.deleted_count, "scope": branch}
    if scope != "all":
        raise HTTPException(status_code=403, detail="Only CRM managers/admins can clear the customer directory")
    if branch:
        res = await db[CONTACTS_COL].delete_many({"branch": branch})
        return {"deleted": res.deleted_count, "scope": branch}
    if str(data.get("confirm") or "") != "YES-CLEAR-ALL":
        raise HTTPException(status_code=400, detail="Confirmation 'YES-CLEAR-ALL' required to clear the whole directory")
    res = await db[CONTACTS_COL].delete_many({})
    return {"deleted": res.deleted_count, "scope": "ALL"}


@router.get("/my-scope")
async def crm_my_scope(employee_id: str = Query(None)):
    """The current user's CRM scope — drives portal UI gating (store-locked
    import/clear, hide clear-all for store users). pt.395 — store heads are view-only; import/clear need the uploader list."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    from helpers.customer_access import can_upload_customer_data, is_store_head
    sh = await is_store_head(employee_id or "")
    u = await db["users"].find_one({"employee_id": str(employee_id or "")}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1}) or {}
    can_upload = await can_upload_customer_data(u)
    return {"scope": scope,
            "branches": list(branches or []) if scope == "branch" else [],
            "is_all": scope == "all",
            "store_head": sh,
            "can_upload": can_upload,
            "can_clear_all": scope == "all" and can_upload,
            "can_manage": scope in ("all", "branch") and not sh}


@router.get("/user-scope/{target_id}")
async def crm_get_user_scope(target_id: str, employee_id: str = Query(None)):
    """Read a user's CRM store access (Permission Center). Admin-only."""
    caller_scope, _ = await resolve_module_scope(db, employee_id, "crm")
    if caller_scope != "all":
        raise HTTPException(status_code=403, detail="Only CRM admins can view CRM store access")
    u = await db["users"].find_one({"employee_id": target_id},
                                   {"_id": 0, "employee_id": 1, "name": 1, "role": 1,
                                    "crm_view_all": 1, "crm_branches": 1, "portal_access": 1,
                                    "crm_access_override": 1, "customer_store_head": 1})
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    return {"employee_id": target_id, "name": u.get("name"), "role": u.get("role"),
            "crm_view_all": bool(u.get("crm_view_all")),
            "store_head": bool(u.get("customer_store_head")),
            "has_portal_scheme": "scheme-customers" in (u.get("portal_access") or []),
            "crm_branches": u.get("crm_branches") or [],
            "crm_access_override": (str(u.get("crm_access_override") or "").lower() or "auto"),
            "crm_access_effective": await resolve_crm_access(target_id),
            "has_portal_crm": "crm-admin" in (u.get("portal_access") or [])}


@router.post("/user-scope")
async def crm_set_user_scope(data: dict):
    """Assign a user's CRM store access (Permission Center). Admin-only.
    crm_view_all=true → sees all stores; else crm_branches = the store(s) they
    manage. Grants portal CRM access automatically when any access is given."""
    caller = str(data.get("employee_id") or "")
    caller_scope, _ = await resolve_module_scope(db, caller, "crm")
    if caller_scope != "all":
        raise HTTPException(status_code=403, detail="Only CRM admins can set CRM store access")
    target = str(data.get("target_employee_id") or "")
    if not target:
        raise HTTPException(status_code=400, detail="target_employee_id required")
    existing = await db["users"].find_one({"employee_id": target}, {"_id": 0, "portal_access": 1})
    if existing is None:
        raise HTTPException(status_code=404, detail="User not found")
    view_all = bool(data.get("crm_view_all"))
    from helpers.branch_scope import normalize_branch
    cb = sorted({normalize_branch(b) for b in (data.get("crm_branches") or []) if b and normalize_branch(b)})
    # pt.395 — store head = view-only, filter-only window into their store's CRM + Scheme customers
    store_head = bool(data.get("store_head")) and not view_all and bool(cb)
    upd = {"crm_view_all": view_all, "crm_branches": ([] if view_all else cb), "customer_store_head": store_head}
    if store_head:
        from helpers.customer_access import get_uploaders, set_uploaders
        ups = await get_uploaders()
        if target in ups:  # a store head can never be an uploader
            await set_uploaders([i for i in ups if i != target], caller)
    # pt.149 — optional CRM access-level override: 'full' | 'wishing' | 'auto'
    unset = {}
    if "crm_access" in data:
        lvl = str(data.get("crm_access") or "").lower()
        if lvl in ("full", "wishing"):
            upd["crm_access_override"] = lvl
        else:  # 'auto' / anything else → clear the override (role-based default)
            unset["crm_access_override"] = ""
    pa = list(existing.get("portal_access") or [])
    has_crm_access = view_all or bool(cb)
    if has_crm_access and "crm-admin" not in pa:
        pa.append("crm-admin")
        upd["portal_access"] = pa
    if store_head and "scheme-customers" not in pa:
        pa.append("scheme-customers")
        upd["portal_access"] = pa
    if not has_crm_access and ("crm-admin" in pa or "scheme-customers" in pa):  # access withdrawn → drop the two customer modules
        upd["portal_access"] = [m for m in pa if m not in ("crm-admin", "scheme-customers")]
    mongo_op = {"$set": upd}
    if unset:
        mongo_op["$unset"] = unset
    await db["users"].update_one({"employee_id": target}, mongo_op)
    return {"success": True, "crm_view_all": view_all, "store_head": store_head,
            "crm_branches": upd["crm_branches"], "portal_crm": has_crm_access,
            "crm_access_effective": await resolve_crm_access(target)}


def _occasion_entry(c, md, otype, days_until, when_label, year, templates):
    """Shared builder for an occasion row (today/upcoming AND missed). Includes
    the VIP-aware wish message, wished status, and call-attempt (no-answer) state."""
    base = {k: c.get(k) for k in ("contact_id", "name", "phone", "email", "country", "city", "branch", "nationality", "dob", "special_day", "vip_tier", "total_value", "total_purchases")}
    nm = (c.get("name") or "").strip()
    nm_words = [w for w in nm.split() if w.strip(".").upper() not in ("MR", "MRS", "MS", "MISS", "DR", "SHRI", "SMT")] or nm.split()
    first = nm_words[0].title() if nm_words else "there"
    # pt.416 — gender touch: "Dear Mr Rajesh" / "Dear Ms Priya" when the gender is known
    g = (c.get("gender") or "").strip().lower()
    salutation = "Mr" if g.startswith("m") else ("Ms" if g.startswith("f") else "")
    greet = f"{salutation} {first}" if salutation and first != "there" else first
    wrec = ((c.get("wished") or {}).get(otype) or {}).get(year) or {}
    arec = ((c.get("call_attempts") or {}).get(otype) or {}).get(year) or {}
    is_priority = bool((c.get("vip_tier") or "").strip())
    tkey = f"{otype}_priority" if is_priority and templates.get(f"{otype}_priority") else otype
    base.update({
        "occasion_type": otype, "occasion_md": md, "days_until": days_until,
        "when": when_label,
        "wish_message": (templates.get(tkey) or "").replace("{name}", greet),
        "salutation": salutation, "gender": c.get("gender") or "",
        "is_priority_wish": is_priority,
        "wished": bool(wrec),
        "wished_by_name": wrec.get("by_name", ""),
        "wished_at": wrec.get("at", ""),
        "attempt_count": int(arec.get("count") or 0),
        "attempt_outcome": arec.get("outcome") or "",
        "attempt_at": arec.get("at", ""),
        "attempt_by_name": arec.get("by_name", ""),
    })
    return base


@router.get("/occasions")
async def crm_occasions(employee_id: str = Query(None), days: int = Query(7)):
    """Customers to call TODAY (birthday/anniversary) + a heads-up for the next `days` (UAE time).
    Drives the 'Reach out today' panels so the team can wish customers and start a conversation."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}

    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    year = str(today.year)
    md_offset = {}
    for i in range(0, max(0, days) + 1):
        d = today + timedelta(days=i)
        md_offset.setdefault(f"{d.month:02d}-{d.day:02d}", i)
    # Query ONLY the customers whose birthday/anniversary falls in this window
    # (DB-side match on month-day), so no occasion is ever missed behind a scan cap.
    window_mds = list(md_offset.keys())
    occ_q = {"$or": [{"dob_md": {"$in": window_mds}}, {"special_day_md": {"$in": window_mds}}]}
    q = {"$and": [occ_q, sf]} if sf else occ_q
    contacts = await db[CONTACTS_COL].find(q, _OCCASION_PROJECTION).to_list(20000)

    settings = await get_crm_settings()
    templates = settings["wish_templates"]

    def _entry(c, md, otype):
        off = md_offset.get(md)
        if off is None:
            return None
        when = "Today" if off == 0 else ("Tomorrow" if off == 1 else f"In {off} days")
        return _occasion_entry(c, md, otype, off, when, year, templates)

    items = []
    for c in contacts:
        for md, otype in [(c.get("dob_md"), "birthday"), (c.get("special_day_md"), "anniversary")]:
            if md:
                e = _entry(c, md, otype)
                if e:
                    items.append(e)
    # Sort: soonest first, then Elite → VIP → others (prioritise high-value
    # customers for greetings), then by name.
    _tier_rank = {"Elite": 0, "VIP": 1}
    items.sort(key=lambda x: (x["days_until"], _tier_rank.get(x.get("vip_tier") or "", 2), (x["name"] or "")))
    # pt.149 privacy — wishing-only users (CRM executives / managers) may greet
    # customers and see the VIP/Elite badge, but NOT the lifetime spend figures.
    access = await resolve_crm_access(employee_id)
    if access != "full":
        for x in items:
            x["total_value"] = None
            x["total_purchases"] = None
    today_list = [x for x in items if x["days_until"] == 0]
    upcoming = [x for x in items if x["days_until"] > 0]
    return {"today": today_list, "upcoming": upcoming,
            "access_level": access,
            "total_today": len(today_list), "total_upcoming": len(upcoming),
            "today_wished": sum(1 for x in today_list if x["wished"]),
            "today_pending": sum(1 for x in today_list if not x["wished"]),
            "date": today.isoformat()}


@router.post("/occasions/wish")
async def mark_wished(data: dict):
    """Toggle a customer's 'wished' status for an occasion (this year). Marked by
    tapping Wish/Call or an explicit toggle; store directors + CRM heads see who
    reached out. Idempotent per (contact, occasion, year)."""
    contact_id = str(data.get("contact_id") or "")
    otype = str(data.get("occasion_type") or "")
    employee_id = str(data.get("employee_id") or "")
    wished = data.get("wished", True)
    if not contact_id or otype not in ("birthday", "anniversary"):
        raise HTTPException(status_code=400, detail="contact_id and a valid occasion_type are required")
    year = str((datetime.now(timezone.utc) + timedelta(hours=4)).year)
    field = f"wished.{otype}.{year}"
    if wished:
        u = await db["users"].find_one({"employee_id": employee_id}, {"_id": 0, "name": 1}) or {}
        rec = {"by": employee_id, "by_name": u.get("name") or employee_id,
               "at": _now_iso(), "channel": str(data.get("channel") or "")}
        # Marking wished clears any prior "no answer" call-attempt flag.
        r = await db[CONTACTS_COL].update_one({"contact_id": contact_id},
                                              {"$set": {field: rec}, "$unset": {f"call_attempts.{otype}.{year}": ""}})
        if r.matched_count == 0:
            raise HTTPException(status_code=404, detail="Contact not found")
        return {"wished": True, **rec}
    await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$unset": {field: ""}})
    return {"wished": False}


@router.post("/occasions/call-attempt")
async def mark_call_attempt(data: dict):
    """Record a call outcome when wishing by phone. `outcome='reached'` marks the
    customer wished; `outcome='no_answer'` logs a 'tried, didn't connect' attempt
    (amber) with a running count so nobody is lost — the team can retry or switch
    to WhatsApp. Idempotent-ish: no_answer increments the counter."""
    contact_id = str(data.get("contact_id") or "")
    otype = str(data.get("occasion_type") or "")
    employee_id = str(data.get("employee_id") or "")
    outcome = str(data.get("outcome") or "no_answer").lower()
    if not contact_id or otype not in ("birthday", "anniversary"):
        raise HTTPException(status_code=400, detail="contact_id and a valid occasion_type are required")
    year = str((datetime.now(timezone.utc) + timedelta(hours=4)).year)
    u = await db["users"].find_one({"employee_id": employee_id}, {"_id": 0, "name": 1}) or {}
    if outcome == "reached":
        rec = {"by": employee_id, "by_name": u.get("name") or employee_id, "at": _now_iso(), "channel": "call"}
        r = await db[CONTACTS_COL].update_one({"contact_id": contact_id},
                                              {"$set": {f"wished.{otype}.{year}": rec},
                                               "$unset": {f"call_attempts.{otype}.{year}": ""}})
        if r.matched_count == 0:
            raise HTTPException(status_code=404, detail="Contact not found")
        return {"wished": True, "outcome": "reached", **rec}
    # no_answer — read current count, bump it, store the latest attempt.
    doc = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0, "call_attempts": 1})
    if doc is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    prev = (((doc.get("call_attempts") or {}).get(otype) or {}).get(year) or {})
    count = int(prev.get("count") or 0) + 1
    arec = {"count": count, "outcome": "no_answer", "at": _now_iso(),
            "by": employee_id, "by_name": u.get("name") or employee_id}
    await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$set": {f"call_attempts.{otype}.{year}": arec}})
    return {"wished": False, "outcome": "no_answer", "attempt_count": count, **arec}


@router.get("/occasions/missed")
async def crm_occasions_missed(employee_id: str = Query(None), days: int = Query(3)):
    """Catch-up list — birthdays/anniversaries in the last `days` (default 3, to
    cover a weekend) that were NEVER wished. Lets the team wish belatedly so no
    valued customer slips through. Same privacy scope + spend-hiding as /occasions."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    year = str(today.year)
    md_back = {}
    for i in range(1, max(1, days) + 1):
        d = today - timedelta(days=i)
        md_back.setdefault(f"{d.month:02d}-{d.day:02d}", i)
    window_mds = list(md_back.keys())
    occ_q = {"$or": [{"dob_md": {"$in": window_mds}}, {"special_day_md": {"$in": window_mds}}]}
    q = {"$and": [occ_q, sf]} if sf else occ_q
    contacts = await db[CONTACTS_COL].find(q, _OCCASION_PROJECTION).to_list(20000)
    settings = await get_crm_settings()
    templates = settings["wish_templates"]
    access = await resolve_crm_access(employee_id)
    items = []
    for c in contacts:
        for md, otype in [(c.get("dob_md"), "birthday"), (c.get("special_day_md"), "anniversary")]:
            if not md or md not in md_back:
                continue
            back = md_back[md]
            e = _occasion_entry(c, md, otype, -back,
                                "Yesterday" if back == 1 else f"{back} days ago",
                                year, templates)
            if e["wished"]:
                continue  # already greeted — not missed
            items.append(e)
    _tier_rank = {"Elite": 0, "VIP": 1}
    items.sort(key=lambda x: (x["days_until"] * -1, _tier_rank.get(x.get("vip_tier") or "", 2), (x["name"] or "")))
    if access != "full":
        for x in items:
            x["total_value"] = None
            x["total_purchases"] = None
    return {"missed": items, "total_missed": len(items),
            "access_level": access, "date": today.isoformat()}


async def compute_wishing_report(sf: dict = None) -> dict:
    """Today's birthday/anniversary wishing progress, grouped by store. `sf` is an
    optional Mongo scope filter (None = all stores). Powers the director 'Daily
    Wishing Report' card + the evening email digest."""
    from collections import defaultdict
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    year = str(today.year)
    md_today = f"{today.month:02d}-{today.day:02d}"
    # DB-side match on today's month-day only (uncapped, exact counts).
    occ_q = {"$or": [{"dob_md": md_today}, {"special_day_md": md_today}]}
    q = {"$and": [occ_q, sf]} if sf else occ_q
    contacts = await db[CONTACTS_COL].find(q, _WISHING_PROJECTION).to_list(20000)

    stores: dict = defaultdict(lambda: {"total": 0, "wished": 0, "pending_list": [], "wishers": defaultdict(int)})
    for c in contacts:
        for md, otype in [(c.get("dob_md"), "birthday"), (c.get("special_day_md"), "anniversary")]:
            if md != md_today:
                continue
            s = stores[(c.get("branch") or "—")]
            s["total"] += 1
            wrec = ((c.get("wished") or {}).get(otype) or {}).get(year) or {}
            if wrec:
                s["wished"] += 1
                s["wishers"][wrec.get("by_name") or wrec.get("by") or "—"] += 1
            else:
                nm = (c.get("name") or "").strip()
                s["pending_list"].append({
                    "contact_id": c.get("contact_id"), "name": nm or "Customer",
                    "phone": c.get("phone") or "", "occasion_type": otype,
                    "vip_tier": c.get("vip_tier") or "",
                })

    out = []
    for br in sorted(stores.keys()):
        s = stores[br]
        pending = len(s["pending_list"])
        out.append({
            "branch": br, "total": s["total"], "wished": s["wished"], "pending": pending,
            "wished_pct": round(s["wished"] / s["total"] * 100) if s["total"] else 0,
            "all_done": pending == 0 and s["total"] > 0,
            "pending_list": s["pending_list"],
            "wishers": sorted([{"by_name": k, "count": v} for k, v in s["wishers"].items()], key=lambda x: -x["count"]),
        })
    tot = sum(x["total"] for x in out)
    tw = sum(x["wished"] for x in out)
    return {
        "date": today.isoformat(), "date_display": today.strftime("%d/%m/%Y"),
        "stores": out,
        "totals": {"total": tot, "wished": tw, "pending": tot - tw,
                   "wished_pct": round(tw / tot * 100) if tot else 0},
    }


@router.get("/wishing-report")
async def crm_wishing_report(employee_id: str = Query(None)):
    """Store-scoped daily wishing report for the caller (director / CRM head)."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    return await compute_wishing_report(sf or None)


async def compute_vip_nudge(scope_filter=None):
    """Today's VIP/Elite customers whose birthday/anniversary is TODAY and who are
    still NOT wished — grouped by store. Used by the afternoon Wisher Nudge (in-app
    banner + email) so no valued customer is missed."""
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    today = now.date()
    md = f"{today.month:02d}-{today.day:02d}"
    year = str(today.year)
    occ_q = {"$or": [{"dob_md": md}, {"special_day_md": md}], "vip_tier": {"$in": ["VIP", "Elite"]}}
    q = {"$and": [occ_q, scope_filter]} if scope_filter else occ_q
    contacts = await db[CONTACTS_COL].find(q, _WISHING_PROJECTION).to_list(20000)
    rank = {"Elite": 0, "VIP": 1}
    items, stores = [], {}
    for c in contacts:
        for occ_md, otype in [(c.get("dob_md"), "birthday"), (c.get("special_day_md"), "anniversary")]:
            if occ_md != md:
                continue
            if (((c.get("wished") or {}).get(otype) or {}).get(year) or {}):
                continue  # already wished
            entry = {"contact_id": c.get("contact_id"), "name": c.get("name"),
                     "vip_tier": c.get("vip_tier"), "occasion_type": otype,
                     "branch": c.get("branch") or ""}
            items.append(entry)
            stores.setdefault(c.get("branch") or "—", []).append(entry)
    items.sort(key=lambda x: (rank.get(x["vip_tier"] or "", 2), x["name"] or ""))
    store_list = [{"branch": b, "count": len(v),
                   "items": sorted(v, key=lambda x: (rank.get(x["vip_tier"] or "", 2), x["name"] or ""))}
                  for b, v in stores.items()]
    store_list.sort(key=lambda s: -s["count"])
    return {"items": items, "total": len(items), "stores": store_list, "date": today.isoformat()}


@router.get("/wisher-nudge")
async def crm_wisher_nudge(employee_id: str = Query(None)):
    """In-app afternoon nudge — this caller's still-unwished VIP/Elite occasions today.
    `nudge_active` turns on from the configured hour (default 16:00 UAE)."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    settings = await get_crm_settings()
    cfg = settings.get("wisher_nudge") or {}
    hour = int(cfg.get("hour_uae", 16))
    data = await compute_vip_nudge(sf or None)
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    data["nudge_active"] = bool(cfg.get("enabled", True)) and now.hour >= hour and data["total"] > 0
    data["nudge_hour"] = hour
    # pt.153 — 6 PM escalation (director + oversight second reminder). When the
    # escalation hour has passed and VIP/Elite are still unwished, the in-app
    # banner switches to the stronger red "escalation" variant.
    esc = settings.get("wisher_escalation") or {}
    esc_hour = int(esc.get("hour_uae", 18))
    data["escalation_active"] = bool(esc.get("enabled", True)) and now.hour >= esc_hour and data["total"] > 0
    data["escalation_hour"] = esc_hour
    return data



@router.get("/wisher-leaderboard")
async def crm_wisher_leaderboard(employee_id: str = Query(None), month: str = Query(None)):
    """Rank staff for a month by how many customers they wished — and how many of
    those were ON TIME (on/before the occasion day) vs belated. Gamifies the
    greeting habit. Scope-aware (own store for directors/executives, all for CRM heads)."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    mth = month if (month and re.match(r"^\d{4}-\d{2}$", month)) else _uae_month()
    yr, mo = int(mth[:4]), int(mth[5:7])
    # Only contacts whose occasion falls in that month could have been wished then.
    month_mds = [f"{mo:02d}-{d:02d}" for d in range(1, 32)]
    occ_q = {"$or": [{"dob_md": {"$in": month_mds}}, {"special_day_md": {"$in": month_mds}}]}
    q = {"$and": [occ_q, sf]} if sf else occ_q
    contacts = await db[CONTACTS_COL].find(q, {"_id": 0, "dob_md": 1, "special_day_md": 1, "wished": 1, "branch": 1}).to_list(20000)
    from collections import defaultdict
    stats = defaultdict(lambda: {"by": "", "by_name": "", "total": 0, "on_time": 0, "late": 0, "branches": set()})
    for c in contacts:
        for md, otype in [(c.get("dob_md"), "birthday"), (c.get("special_day_md"), "anniversary")]:
            if not md or md not in month_mds:
                continue
            wrec = ((c.get("wished") or {}).get(otype) or {}).get(str(yr)) or {}
            if not wrec:
                continue
            at = wrec.get("at")
            if not at:
                continue
            try:
                wished_dt = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
                wished_date = (wished_dt + timedelta(hours=4)).date() if wished_dt.tzinfo else wished_dt.date()
            except (ValueError, TypeError):
                continue
            # Only count wishes actually made in the requested month.
            if not (wished_date.year == yr and wished_date.month == mo):
                continue
            try:
                occ_date = datetime(yr, int(md[:2]), int(md[3:5])).date()
            except ValueError:
                continue
            by = wrec.get("by") or wrec.get("by_name") or "—"
            s = stats[by]
            s["by"] = wrec.get("by") or ""
            s["by_name"] = wrec.get("by_name") or wrec.get("by") or "—"
            s["total"] += 1
            if wished_date <= occ_date:
                s["on_time"] += 1
            else:
                s["late"] += 1
            if c.get("branch"):
                s["branches"].add(c.get("branch"))
    rows = []
    for s in stats.values():
        rows.append({"by": s["by"], "by_name": s["by_name"], "total": s["total"],
                     "on_time": s["on_time"], "late": s["late"],
                     "on_time_pct": round(s["on_time"] / s["total"] * 100) if s["total"] else 0,
                     "branches": sorted(s["branches"])})
    rows.sort(key=lambda x: (-x["on_time"], -x["total"], x["by_name"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return {"month": mth, "wishers": rows,
            "totals": {"wishers": len(rows),
                       "wished": sum(r["total"] for r in rows),
                       "on_time": sum(r["on_time"] for r in rows),
                       "late": sum(r["late"] for r in rows)}}


# ========== LEADS ==========

@router.get("/leads")
async def list_leads(
    stage: str = Query(None),
    branch: str = Query(None),
    assigned_to: str = Query(None),
    priority: str = Query(None),
    search: str = Query(None),
    employee_id: str = Query(None),
    skip: int = 0,
    limit: int = 50
):
    query = {}
    if stage:
        query["stage"] = stage
    if branch:
        query["branch"] = branch.upper()
    if assigned_to:
        query["assigned_to"] = assigned_to
    if priority:
        query["priority"] = priority
    and_parts = []
    if search:
        and_parts.append({"$or": [
            {"title": {"$regex": search, "$options": "i"}},
            {"contact_name": {"$regex": search, "$options": "i"}},
            {"contact_phone": {"$regex": search, "$options": "i"}},
        ]})
    # Own / Store / All privacy — a lead is "owned" if the user created it OR
    # it's assigned to them.
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by", "assigned_to"])
    if sf:
        and_parts.append(sf)
    if and_parts:
        query["$and"] = and_parts
    total = await db[LEADS_COL].count_documents(query)
    leads = await db[LEADS_COL].find(query, {"_id": 0}).sort("updated_at", -1).skip(skip).limit(limit).to_list(limit)
    return {"leads": leads, "total": total}


@router.get("/leads/{lead_id}")
async def get_lead(lead_id: str):
    lead = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0})
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


@router.post("/leads")
async def create_lead(data: dict):
    if not data.get("title"):
        raise HTTPException(status_code=400, detail="title is required")
    contact_name = validate_name(data.get("contact_name", ""), "Contact Name")
    contact_phone = validate_phone(data.get("contact_phone", ""))
    estimated_value = validate_numeric(data.get("estimated_value"), "Estimated Value")

    stage = (data.get("stage") or "mql").strip().lower()
    if stage not in LEAD_STAGES:
        stage = "mql"

    now = _now_iso()
    created_by = data.get("created_by", "")
    created_by_name = data.get("created_by_name", "")
    qualification = normalize_qualification(data.get("qualification") or {})
    wa = str(data.get("whatsapp_number") or "").strip()

    lead = {
        "lead_id": f"L-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "title": data["title"],
        "contact_name": contact_name.upper(),
        "contact_phone": contact_phone,
        "whatsapp_number": wa,
        "contact_email": data.get("contact_email", ""),
        "contact_id": data.get("contact_id"),
        "source": data.get("source", "Walk-in"),
        "stage": stage,
        "priority": data.get("priority", "warm"),
        "branch": data.get("branch", "").upper(),
        "assigned_to": data.get("assigned_to", ""),
        "assigned_to_name": data.get("assigned_to_name", ""),
        "estimated_value": estimated_value,
        "product_interest": data.get("product_interest", ""),
        "notes": data.get("notes", ""),
        "tags": data.get("tags", []),
        "next_follow_up": data.get("next_follow_up"),
        # --- Meta Ads lead-capture + jewelry qualification ---
        "meta_lead_id": data.get("meta_lead_id"),
        "qualification": qualification,
        "design_links": [str(x).strip() for x in (data.get("design_links") or []) if str(x).strip()],
        "attachments": [],
        "store_stage": "",
        "store_stage_at": None,
        "transfer": {"transferred": False},
        "status_history": [_history_entry(None, stage, created_by, created_by_name, "Lead created")],
        "won_date": None,
        "lost_reason": data.get("lost_reason"),
        "created_by": created_by,
        "created_by_name": created_by_name,
        "created_at": now,
        "updated_at": now,
    }
    # Auto lead-score (0-100). A caller-supplied score is treated as a manual override.
    _settings = await get_crm_settings()
    if data.get("lead_score") not in (None, ""):
        lead["lead_score"] = max(0, min(100, int(validate_numeric(data.get("lead_score"), "Lead Score"))))
        lead["lead_score_override"] = True
    else:
        lead["lead_score"] = compute_lead_score(lead, _settings["score_weights"])
        lead["lead_score_override"] = False
    if stage == WON_STAGE:
        lead["won_date"] = now

    await db[LEADS_COL].insert_one(lead)
    lead.pop("_id", None)
    return lead


@router.put("/leads/{lead_id}")
async def update_lead(lead_id: str, data: dict):
    now = _now_iso()
    data.pop("_id", None)
    data.pop("lead_id", None)
    reason = str(data.pop("reason", "") or "")
    updated_by = data.get("updated_by", "")
    updated_by_name = data.get("updated_by_name", "") or data.get("assigned_to_name", "")

    existing = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Lead not found")

    data["updated_at"] = now
    push = {}

    # Normalize qualification + auto-rescore (unless a manual override is/was set).
    if "qualification" in data:
        data["qualification"] = normalize_qualification(data["qualification"])
    if data.get("lead_score") not in (None, ""):
        data["lead_score"] = max(0, min(100, int(validate_numeric(data.get("lead_score"), "Lead Score"))))
        data["lead_score_override"] = True
    elif "qualification" in data and not existing.get("lead_score_override"):
        _settings = await get_crm_settings()
        merged = {**existing, **data}
        data["lead_score"] = compute_lead_score(merged, _settings["score_weights"])

    # Stage change → validate, set won_date, log history + activity.
    if "stage" in data and existing.get("stage") != data["stage"]:
        new_stage = (data["stage"] or "").strip().lower()
        if new_stage not in LEAD_STAGES:
            raise HTTPException(status_code=400, detail=f"Invalid stage '{new_stage}'")
        data["stage"] = new_stage
        if new_stage == WON_STAGE:
            data["won_date"] = now
        push["status_history"] = _history_entry(existing.get("stage"), new_stage, updated_by, updated_by_name, reason)
        await db[ACTIVITIES_COL].insert_one({
            "activity_id": f"A-{int(datetime.now(timezone.utc).timestamp()*1000)}",
            "lead_id": lead_id,
            "type": "other",
            "title": f"Status: {STAGE_LABELS.get(existing.get('stage'), existing.get('stage'))} → {STAGE_LABELS.get(new_stage, new_stage)}",
            "notes": reason,
            "done_by": updated_by,
            "created_at": now,
        })

    # Track owner (assignment) changes — for the audit trail.
    if "assigned_to" in data:
        if str(existing.get("assigned_to") or "") != str(data.get("assigned_to") or ""):
            to_name = data.get("assigned_to_name") or data.get("assigned_to") or "unassigned"
            await db[ACTIVITIES_COL].insert_one({
                "activity_id": f"A-{int(datetime.now(timezone.utc).timestamp()*1000)}",
                "lead_id": lead_id,
                "type": "other",
                "title": f"Assigned to {to_name}",
                "notes": "",
                "done_by": updated_by,
                "created_at": now,
            })

    update_doc = {"$set": data}
    if push:
        update_doc["$push"] = push
    await db[LEADS_COL].update_one({"lead_id": lead_id}, update_doc)
    updated = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0})
    return updated


@router.put("/leads/{lead_id}/transfer")
async def transfer_lead(lead_id: str, data: dict):
    """Mandatory hand-off from central CRM to a STORE + a store executive.
    Sets branch + owner, flips the transfer flag, seeds the store sub-stage,
    and records the change in the status history + activity trail."""
    branch = str(data.get("branch") or "").strip().upper()
    assigned_to = str(data.get("assigned_to") or "").strip()
    assigned_to_name = str(data.get("assigned_to_name") or "").strip()
    by = data.get("updated_by", "")
    by_name = data.get("updated_by_name", "")
    if not branch:
        raise HTTPException(status_code=400, detail="A store (branch) is required to transfer a lead")
    if not assigned_to:
        raise HTTPException(status_code=400, detail="A store executive (assignee) is required to transfer a lead")

    existing = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Lead not found")

    now = _now_iso()
    set_doc = {
        "branch": branch,
        "assigned_to": assigned_to,
        "assigned_to_name": assigned_to_name,
        "store_stage": data.get("store_stage") or "designs_sent",
        "store_stage_at": now,
        "transfer": {
            "transferred": True,
            "transferred_to_branch": branch,
            "transferred_at": now,
            "transferred_by": by,
            "transferred_by_name": by_name,
        },
        "updated_at": now,
    }
    # Advance an early-stage lead to SQL on transfer if it's still MQL.
    if existing.get("stage") == "mql":
        set_doc["stage"] = "sql"
        push_hist = _history_entry("mql", "sql", by, by_name, f"Transferred to {branch}")
    else:
        push_hist = _history_entry(existing.get("stage"), existing.get("stage"), by, by_name, f"Transferred to {branch}")
    await db[LEADS_COL].update_one({"lead_id": lead_id}, {"$set": set_doc, "$push": {"status_history": push_hist}})
    await db[ACTIVITIES_COL].insert_one({
        "activity_id": f"A-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "lead_id": lead_id, "type": "other",
        "title": f"Transferred to {branch} · owner {assigned_to_name or assigned_to}",
        "notes": "", "done_by": by, "created_at": now,
    })
    return await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0})


@router.put("/leads/{lead_id}/store-stage")
async def set_store_stage(lead_id: str, data: dict):
    """Store team progress after transfer: designs_sent → visit_scheduled → pricing → closing."""
    stage = str(data.get("store_stage") or "").strip()
    if stage and stage not in STORE_STAGES:
        raise HTTPException(status_code=400, detail=f"Invalid store stage '{stage}'")
    existing = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0, "store_stage": 1})
    if not existing:
        raise HTTPException(status_code=404, detail="Lead not found")
    now = _now_iso()
    set_doc = {"store_stage": stage, "store_stage_at": now, "updated_at": now}
    if data.get("visit_date"):
        set_doc["visit_date"] = data.get("visit_date")
    await db[LEADS_COL].update_one({"lead_id": lead_id}, {"$set": set_doc})
    await db[ACTIVITIES_COL].insert_one({
        "activity_id": f"A-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "lead_id": lead_id, "type": "other",
        "title": f"Store step: {STORE_STAGE_LABELS.get(stage, stage or 'cleared')}",
        "notes": data.get("note", ""), "done_by": data.get("updated_by", ""), "created_at": now,
    })
    return await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0})


@router.delete("/leads/{lead_id}")
async def delete_lead(lead_id: str):
    result = await db[LEADS_COL].delete_one({"lead_id": lead_id})
    await db[ACTIVITIES_COL].delete_many({"lead_id": lead_id})
    await db[ATTACHMENTS_COL].delete_many({"lead_id": lead_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Lead not found")
    return {"success": True}


# ========== LEAD ATTACHMENTS (customer-shared design photos + links) ==========

_IMG_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


@router.post("/leads/{lead_id}/attachments")
async def upload_lead_attachment(
    lead_id: str,
    file: UploadFile = File(...),
    added_by: str = Form(""),
    added_by_name: str = Form(""),
):
    """Attach a customer-shared design PHOTO to a lead. Stored in MongoDB
    (works across preview + production, no external cloud account)."""
    lead = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0, "lead_id": 1})
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=413, detail="Image too large (max 10 MB)")
    ctype = (file.content_type or "").lower()
    if ctype not in _IMG_TYPES:
        raise HTTPException(status_code=415, detail="Only JPG, PNG, WEBP or GIF images are accepted")
    now = _now_iso()
    aid = uuid.uuid4().hex
    await db[ATTACHMENTS_COL].insert_one({
        "attachment_id": aid, "lead_id": lead_id, "content_type": ctype,
        "filename": file.filename or f"design-{aid}", "size": len(content),
        "data": content, "created_at": now,
    })
    ref = {
        "attachment_id": aid, "kind": "photo",
        "url": f"/api/crm/attachments/{aid}",
        "filename": file.filename or f"design-{aid}",
        "content_type": ctype, "added_by": added_by, "added_by_name": added_by_name,
        "added_at": now,
    }
    await db[LEADS_COL].update_one({"lead_id": lead_id}, {"$push": {"attachments": ref}, "$set": {"updated_at": now}})
    return ref


@router.post("/leads/{lead_id}/links")
async def add_lead_link(lead_id: str, data: dict):
    """Attach a customer-shared design LINK/URL to a lead."""
    url = str(data.get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="A link (URL) is required")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    lead = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0, "lead_id": 1})
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    now = _now_iso()
    await db[LEADS_COL].update_one({"lead_id": lead_id}, {"$push": {"design_links": url}, "$set": {"updated_at": now}})
    return await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0})


@router.get("/attachments/{attachment_id}")
async def get_lead_attachment(attachment_id: str):
    doc = await db[ATTACHMENTS_COL].find_one({"attachment_id": attachment_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Attachment not found")
    data = doc.get("data")
    if isinstance(data, bytes):
        raw = data
    elif hasattr(data, "encode"):
        raw = data.encode()
    else:
        raw = bytes(data)
    return Response(content=raw, media_type=doc.get("content_type", "image/jpeg"),
                    headers={"Cache-Control": "public, max-age=86400"})


# ========== ACTIVITIES ==========

@router.get("/activities/{lead_id}")
async def list_activities(lead_id: str):
    activities = await db[ACTIVITIES_COL].find({"lead_id": lead_id}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return {"activities": activities}


@router.post("/activities")
async def create_activity(data: dict):
    now = datetime.now(timezone.utc).isoformat()
    activity = {
        "activity_id": f"A-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "lead_id": data.get("lead_id", ""),
        "contact_id": data.get("contact_id"),
        "type": data.get("type", "other"),
        "title": data.get("title", ""),
        "notes": data.get("notes", ""),
        "outcome": data.get("outcome", ""),
        "done_by": data.get("done_by", ""),
        "done_by_name": data.get("done_by_name", ""),
        "created_at": now,
    }
    await db[ACTIVITIES_COL].insert_one(activity)
    activity.pop("_id", None)

    # Update lead's updated_at
    if data.get("lead_id"):
        await db[LEADS_COL].update_one(
            {"lead_id": data["lead_id"]},
            {"$set": {"updated_at": now}}
        )

    return activity


# ========== PIPELINE / DASHBOARD ==========

@router.get("/dashboard")
async def crm_dashboard(
    branch: str = Query(None),
    assigned_to: str = Query(None),
    employee_id: str = Query(None)
):
    match = {}
    if branch:
        match["branch"] = branch.upper()
    if assigned_to:
        match["assigned_to"] = assigned_to

    # Own / Store / All privacy — scope the leads AND contacts the dashboard
    # aggregates over so the numbers match what the user can actually see.
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    lead_sf = build_scope_filter(scope, branches, employee_id, ["created_by", "assigned_to"])
    if lead_sf:
        match = {"$and": [match, lead_sf]} if match else lead_sf
    contacts_match = {}
    contact_sf = build_scope_filter(scope, branches, employee_id, ["created_by"])
    if contact_sf:
        contacts_match = contact_sf

    # Stage-wise pipeline
    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$stage",
            "count": {"$sum": 1},
            "total_value": {"$sum": "$estimated_value"},
        }}
    ]
    stage_data = await db[LEADS_COL].aggregate(pipeline).to_list(None)
    stages = {s["_id"]: {"count": s["count"], "value": round(s["total_value"], 2)} for s in stage_data}

    # Priority breakdown
    priority_pipeline = [
        {"$match": {**match, "stage": {"$nin": TERMINAL_STAGES}}},
        {"$group": {
            "_id": "$priority",
            "count": {"$sum": 1},
        }}
    ]
    priority_data = await db[LEADS_COL].aggregate(priority_pipeline).to_list(None)
    priorities = {p["_id"]: p["count"] for p in priority_data}

    # Source breakdown
    source_pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$source",
            "count": {"$sum": 1},
        }}
    ]
    source_data = await db[LEADS_COL].aggregate(source_pipeline).to_list(None)
    sources = {s["_id"]: s["count"] for s in source_data}

    # Recent activities — scoped to the leads the user can actually see.
    recent_match = {}
    if scope != "all":
        scoped_lead_ids = await db[LEADS_COL].distinct("lead_id", match)
        recent_match = {"lead_id": {"$in": scoped_lead_ids}}
    recent_activities = await db[ACTIVITIES_COL].find(recent_match, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)

    # Totals
    total_leads = await db[LEADS_COL].count_documents(match)
    total_contacts = await db[CONTACTS_COL].count_documents(contacts_match)
    open_leads = await db[LEADS_COL].count_documents({**match, "stage": {"$nin": TERMINAL_STAGES}})
    won_leads = stages.get(WON_STAGE, {}).get("count", 0)
    won_value = stages.get(WON_STAGE, {}).get("value", 0)

    return {
        "total_leads": total_leads,
        "total_contacts": total_contacts,
        "open_leads": open_leads,
        "won_leads": won_leads,
        "won_value": won_value,
        "stages": stages,
        "priorities": priorities,
        "sources": sources,
        "recent_activities": recent_activities,
    }


@router.get("/config")
async def crm_config():
    settings = await get_crm_settings()
    cfg = crm_config_payload(settings)
    cfg["lead_priorities"] = LEAD_PRIORITIES
    cfg["activity_types"] = ACTIVITY_TYPES
    return cfg


@router.get("/settings")
async def crm_get_settings():
    """Admin-tunable CRM settings (score weights, score cutoffs, per-step store
    idle-day thresholds, daily-digest schedule). Read-open; writes are admin-only."""
    s = await get_crm_settings()
    s["defaults"] = {
        "score_weights": DEFAULT_SCORE_WEIGHTS,
        "score_cutoffs": DEFAULT_SCORE_CUTOFFS,
        "store_idle_days": DEFAULT_STORE_IDLE_DAYS,
        "wish_templates": DEFAULT_WISH_TEMPLATES,
        "vip_tiers": DEFAULT_VIP_TIERS,
    }
    return s


@router.put("/settings")
async def crm_update_settings(data: dict):
    """Admin-only. Save score weights / cutoffs / per-step idle days / digest
    schedule, then re-score every lead that is NOT a manual override."""
    await _require_admin(str(data.get("employee_id") or data.get("updated_by") or ""))
    update = {}
    if isinstance(data.get("score_weights"), dict):
        w = {}
        for k in DEFAULT_SCORE_WEIGHTS:
            try:
                w[k] = max(0, min(100, int(round(float(data["score_weights"].get(k, DEFAULT_SCORE_WEIGHTS[k]))))))
            except (ValueError, TypeError):
                w[k] = DEFAULT_SCORE_WEIGHTS[k]
        update["score_weights"] = w
    if isinstance(data.get("score_cutoffs"), dict):
        c = {}
        for k in DEFAULT_SCORE_CUTOFFS:
            try:
                c[k] = max(0, min(100, int(round(float(data["score_cutoffs"].get(k, DEFAULT_SCORE_CUTOFFS[k]))))))
            except (ValueError, TypeError):
                c[k] = DEFAULT_SCORE_CUTOFFS[k]
        update["score_cutoffs"] = c
    if isinstance(data.get("store_idle_days"), dict):
        d = {}
        for k in DEFAULT_STORE_IDLE_DAYS:
            try:
                d[k] = max(0, min(60, int(round(float(data["store_idle_days"].get(k, DEFAULT_STORE_IDLE_DAYS[k]))))))
            except (ValueError, TypeError):
                d[k] = DEFAULT_STORE_IDLE_DAYS[k]
        update["store_idle_days"] = d
    if isinstance(data.get("store_idle_digest"), dict):
        dg = data["store_idle_digest"]
        update["store_idle_digest"] = {
            "enabled": bool(dg.get("enabled", True)),
            "hour_uae": max(0, min(23, int(dg.get("hour_uae", 9) or 9))),
        }
    if isinstance(data.get("wish_templates"), dict):
        wt = data["wish_templates"]
        update["wish_templates"] = {
            "birthday": (str(wt.get("birthday") or "").strip() or DEFAULT_WISH_TEMPLATES["birthday"])[:1000],
            "anniversary": (str(wt.get("anniversary") or "").strip() or DEFAULT_WISH_TEMPLATES["anniversary"])[:1000],
            "birthday_priority": (str(wt.get("birthday_priority") or "").strip() or DEFAULT_WISH_TEMPLATES["birthday_priority"])[:1000],
            "anniversary_priority": (str(wt.get("anniversary_priority") or "").strip() or DEFAULT_WISH_TEMPLATES["anniversary_priority"])[:1000],
        }
    if isinstance(data.get("vip_tiers"), list):
        tiers = []
        for t in data["vip_tiers"]:
            if not isinstance(t, dict):
                continue
            label = str(t.get("label") or "").strip()[:40]
            try:
                mv = float(t.get("min_value") or 0)
            except (TypeError, ValueError):
                mv = 0
            if label and mv > 0:
                tiers.append({"label": label, "min_value": round(mv, 2)})
        tiers.sort(key=lambda x: x["min_value"])
        update["vip_tiers"] = tiers or DEFAULT_VIP_TIERS
    if "milestone_gap" in data:
        try:
            update["milestone_gap"] = max(0, round(float(data.get("milestone_gap") or 0), 2))
        except (TypeError, ValueError):
            update["milestone_gap"] = DEFAULT_MILESTONE_GAP
    if "offer_template" in data:
        update["offer_template"] = (str(data.get("offer_template") or "").strip() or DEFAULT_OFFER_TEMPLATE)[:1000]
    for _wk, _dfh in (("wisher_nudge", 16), ("wisher_escalation", 18)):
        if isinstance(data.get(_wk), dict):
            _w = data[_wk]
            update[_wk] = {
                "enabled": bool(_w.get("enabled", True)),
                "hour_uae": max(0, min(23, int(_w.get("hour_uae", _dfh) or _dfh))),
            }
    update["updated_at"] = _now_iso()
    await db[SETTINGS_COL].update_one({"_id": "crm_settings"}, {"$set": update}, upsert=True)

    # Re-score all non-override leads with the new weights.
    settings = await get_crm_settings()
    rescored = 0
    if "score_weights" in update:
        async for lead in db[LEADS_COL].find({"$or": [{"lead_score_override": {"$ne": True}}, {"lead_score_override": {"$exists": False}}]}, {"_id": 0}):
            ns = compute_lead_score(lead, settings["score_weights"])
            if ns != lead.get("lead_score"):
                await db[LEADS_COL].update_one({"lead_id": lead["lead_id"]}, {"$set": {"lead_score": ns}})
                rescored += 1
    return {"success": True, "settings": settings, "rescored": rescored}


@router.get("/store-idle")
async def crm_store_idle(employee_id: str = Query(None)):
    """In-app nudge: transferred leads sitting too long at a store step (scoped)."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by", "assigned_to"])
    res = await get_store_idle_leads(sf if sf else None)
    return res


# ========== FOLLOW-UP REMINDERS ==========

@router.get("/follow-ups")
async def get_follow_ups(
    assigned_to: str = Query(None),
    branch: str = Query(None),
    employee_id: str = Query(None)
):
    """Get leads with upcoming/overdue follow-ups, sorted by urgency."""
    now = datetime.now(timezone.utc).isoformat()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    week_ahead = (datetime.now(timezone.utc) + timedelta(days=7)).strftime("%Y-%m-%d")

    match = {
        "next_follow_up": {"$ne": None, "$exists": True},
        "stage": {"$nin": TERMINAL_STAGES}
    }
    if assigned_to:
        match["assigned_to"] = assigned_to
    if branch:
        match["branch"] = branch.upper()

    # Own / Store / All privacy.
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by", "assigned_to"])
    if sf:
        match = {"$and": [match, sf]}

    leads = await db[LEADS_COL].find(match, {"_id": 0}).sort("next_follow_up", 1).to_list(200)

    overdue = []
    today_list = []
    upcoming = []
    for lead in leads:
        fu = lead.get("next_follow_up", "")
        if not fu:
            continue
        fu_date = fu[:10] if len(fu) >= 10 else fu
        if fu_date < today:
            lead["follow_up_status"] = "overdue"
            overdue.append(lead)
        elif fu_date == today:
            lead["follow_up_status"] = "today"
            today_list.append(lead)
        elif fu_date <= week_ahead:
            lead["follow_up_status"] = "upcoming"
            upcoming.append(lead)

    return {
        "overdue": overdue,
        "today": today_list,
        "upcoming": upcoming,
        "total_overdue": len(overdue),
        "total_today": len(today_list),
        "total_upcoming": len(upcoming),
    }


@router.get("/stale-leads")
async def stale_leads(
    employee_id: str = Query(None),
    days: int = Query(14),
    branch: str = Query(None)
):
    """Leads that risk slipping through the cracks — for oversight (e.g. the
    central CRM team). Returns two buckets (privacy-scoped like every other
    CRM read):
      - unassigned: open leads with no owner
      - stale:      open leads with no future follow-up AND no touch in `days`
    """
    days = max(1, min(int(days or 14), 180))
    today_dt = datetime.now(timezone.utc)
    today = today_dt.strftime("%Y-%m-%d")
    cutoff = (today_dt - timedelta(days=days)).strftime("%Y-%m-%d")

    base = {"stage": {"$nin": TERMINAL_STAGES}}
    if branch:
        base["branch"] = branch.upper()
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by", "assigned_to"])
    if sf:
        base = {"$and": [base, sf]}

    leads = await db[LEADS_COL].find(base, {"_id": 0}).to_list(1000)

    unassigned, stale = [], []
    for lead in leads:
        assigned = str(lead.get("assigned_to") or "").strip()
        fu = str(lead.get("next_follow_up") or "")[:10]
        upd = str(lead.get("updated_at") or lead.get("created_at") or "")[:10]
        has_future_fu = bool(fu) and fu >= today
        if not assigned:
            lead["attention_reason"] = "unassigned"
            unassigned.append(lead)
        elif (not has_future_fu) and upd and upd < cutoff:
            try:
                idle = (today_dt.date() - datetime.strptime(upd, "%Y-%m-%d").date()).days
            except Exception:
                idle = days
            lead["attention_reason"] = "no_follow_up"
            lead["idle_days"] = idle
            stale.append(lead)

    stale.sort(key=lambda l: l.get("idle_days", 0), reverse=True)
    unassigned.sort(key=lambda l: str(l.get("updated_at") or ""))
    return {
        "days": days,
        "unassigned": unassigned,
        "stale": stale,
        "total_unassigned": len(unassigned),
        "total_stale": len(stale),
    }


def _month_bounds(month):
    """(start_iso, end_exclusive_iso, 'YYYY-MM') for a month in UAE time."""
    from datetime import date
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    try:
        if month and len(str(month)) == 7:
            y, m = int(str(month)[:4]), int(str(month)[5:7])
        else:
            y, m = now.year, now.month
    except Exception:
        y, m = now.year, now.month
    start = date(y, m, 1)
    end = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    return start.isoformat(), end.isoformat(), f"{y}-{m:02d}"


_MON = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _leaderboard_bounds(period, offset):
    """(start_iso, end_exclusive_iso, label) for a month/quarter shifted by
    `offset` periods from the current UAE month/quarter (0 = current, -1 = previous)."""
    from datetime import date
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    try:
        offset = int(offset)
    except Exception:
        offset = 0
    if period == "quarter":
        q0 = (now.year * 4) + ((now.month - 1) // 3)   # absolute quarter index
        qi = q0 + offset
        y, q = qi // 4, qi % 4
        sm = q * 3 + 1
        start = date(y, sm, 1)
        end = date(y + 1, 1, 1) if q == 3 else date(y, sm + 3, 1)
        return start.isoformat(), end.isoformat(), f"Q{q + 1} {y}"
    # month
    mi = (now.year * 12) + (now.month - 1) + offset
    y, m = mi // 12, (mi % 12) + 1
    start = date(y, m, 1)
    end = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    return start.isoformat(), end.isoformat(), f"{_MON[m]} {y}"


@router.get("/leaderboard")
async def crm_leaderboard(
    employee_id: str = Query(None),
    month: str = Query(None),
    period: str = Query("month"),
    offset: int = Query(0),
    branch: str = Query(None),
):
    """Store + salesperson leaderboard for leads marked WON in a month or quarter
    — ranked by both count and AED value. Privacy-scoped like every CRM read
    (incharge = all stores; a director = their store only). `period`=month|quarter,
    `offset`=0 current / -1 previous. Legacy `month=YYYY-MM` still honoured."""
    if month:
        start, end, label = _month_bounds(month)
    else:
        start, end, label = _leaderboard_bounds(period, offset)
    base = {"stage": WON_STAGE}
    if branch:
        base["branch"] = branch.upper()
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by", "assigned_to"])
    if sf:
        base = {"$and": [base, sf]}

    won = await db[LEADS_COL].find(base, {"_id": 0}).to_list(5000)
    stores, people = {}, {}
    total_count, total_value = 0, 0.0
    for l in won:
        when = str(l.get("won_date") or l.get("updated_at") or l.get("created_at") or "")[:10]
        if not when or not (start <= when < end):
            continue
        val = float(l.get("estimated_value") or 0)
        br = (l.get("branch") or "—") or "—"
        s = stores.setdefault(br, {"branch": br, "won_count": 0, "won_value": 0.0})
        s["won_count"] += 1
        s["won_value"] += val
        pid = str(l.get("assigned_to") or "").strip() or "unassigned"
        p = people.setdefault(pid, {
            "employee_id": pid,
            "name": l.get("assigned_to_name") or ("Unassigned" if pid == "unassigned" else pid),
            "branch": br,
            "won_count": 0, "won_value": 0.0,
        })
        p["won_count"] += 1
        p["won_value"] += val
        total_count += 1
        total_value += val

    stores_list = sorted(stores.values(), key=lambda x: (x["won_count"], x["won_value"]), reverse=True)
    people_list = sorted(people.values(), key=lambda x: (x["won_count"], x["won_value"]), reverse=True)[:10]
    return {
        "month": label,
        "label": label,
        "period": ("quarter" if period == "quarter" and not month else "month"),
        "stores": stores_list,
        "salespeople": people_list,
        "total_won": total_count,
        "total_value": total_value,
    }


@router.get("/assignable-staff")
async def assignable_staff(
    employee_id: str = Query(None),
    branch: str = Query(None),
    search: str = Query(None)
):
    """Active staff a user may assign a lead to — scoped like every CRM read
    (own → self only; branch → their store(s); all → everyone). Used by the
    one-tap "Assign owner" picker."""
    from helpers.branch_scope import branch_match_regex
    scope, branches = await resolve_module_scope(db, employee_id, "crm")

    q = {"status": "active"}
    if search:
        q["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"employee_id": {"$regex": search, "$options": "i"}},
        ]

    # Branch preference from the caller (usually the lead's branch).
    branch_conds = []
    if branch:
        branch_conds.append({"branch_id": branch_match_regex(branch)})

    if scope == "own":
        q["employee_id"] = employee_id
    elif scope == "branch":
        allowed = branches or ["__NO_ACCESS__"]
        q.setdefault("$and", []).append({"$or": [{"branch_id": branch_match_regex(b)} for b in allowed]})

    if branch_conds:
        q.setdefault("$and", []).append(branch_conds[0])

    rows = await db.users.find(
        q, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "role": 1, "designation": 1}
    ).sort("name", 1).limit(300).to_list(300)
    return {"staff": rows, "total": len(rows)}





@router.put("/leads/{lead_id}/follow-up")
async def set_follow_up(lead_id: str, data: dict):
    """Set or update the next follow-up date for a lead."""
    now = datetime.now(timezone.utc).isoformat()
    follow_up_date = data.get("next_follow_up")
    follow_up_note = data.get("note", "")

    update = {"updated_at": now}
    if follow_up_date:
        update["next_follow_up"] = follow_up_date
    else:
        update["next_follow_up"] = None

    result = await db[LEADS_COL].update_one({"lead_id": lead_id}, {"$set": update})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Lead not found")

    # Log follow-up activity
    activity = {
        "activity_id": f"A-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "lead_id": lead_id,
        "type": "follow_up",
        "title": f"Follow-up {'set for ' + follow_up_date if follow_up_date else 'cleared'}",
        "notes": follow_up_note,
        "done_by": data.get("done_by", ""),
        "done_by_name": data.get("done_by_name", ""),
        "created_at": now,
    }
    await db[ACTIVITIES_COL].insert_one(activity)

    updated = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0})
    return updated


# ========== CUSTOMER PURCHASE HISTORY ==========

@router.get("/contacts/{contact_id}/detail")
async def contact_detail(contact_id: str):
    """Get contact with purchase history summary."""
    contact = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0})
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")

    # Find leads linked to this contact
    linked_leads = await db[LEADS_COL].find(
        {"$or": [{"contact_id": contact_id}, {"contact_name": contact["name"]}]},
        {"_id": 0}
    ).sort("updated_at", -1).to_list(50)

    # Find activities for this contact
    activities = await db[ACTIVITIES_COL].find(
        {"$or": [{"contact_id": contact_id}] + [{"lead_id": l["lead_id"]} for l in linked_leads] if linked_leads else [{"contact_id": contact_id}]},
        {"_id": 0}
    ).sort("created_at", -1).to_list(50)

    # Search sales data by customer name (fuzzy match)
    purchase_history = []
    purchase_summary = {"total_purchases": 0, "total_value": 0, "branches": set(), "categories": {}}
    name = (contact.get("name") or "").strip()
    if name:
        # In the sales upload the customer name is stored in `invoice_no`. Match it
        # regardless of internal spacing, then roll up per visit (date + branch).
        pattern = "^" + r"\s+".join(re.escape(p) for p in name.split() if p) + "$"
        sales_pipeline = [
            {"$match": {"invoice_no": {"$regex": pattern, "$options": "i"}}},
            {"$group": {
                "_id": {"date": "$date", "branch": "$branch"},
                "items": {"$sum": 1},
                "total_amount": {"$sum": "$sales_amount"},
                "net_amount": {"$sum": "$net_amount"},
                "categories": {"$addToSet": "$article_type"},
                "gross_wt": {"$sum": "$gross_wt"},
            }},
            {"$sort": {"_id.date": -1}},
            {"$limit": 100}
        ]
        try:
            purchases = await db[SALES_INVOICES_COL].aggregate(sales_pipeline).to_list(100)
            for p in purchases:
                purchase_history.append({
                    "date": p["_id"]["date"],
                    "branch": p["_id"]["branch"],
                    "items": p["items"],
                    "total_amount": round(p["total_amount"], 2),
                    "net_amount": round(p["net_amount"], 2),
                    "categories": [c for c in p["categories"] if c],
                    "gross_wt": round(p["gross_wt"], 3),
                })
                purchase_summary["total_purchases"] += 1
                purchase_summary["total_value"] += p["net_amount"]
                purchase_summary["branches"].add(p["_id"]["branch"])
                for cat in p["categories"]:
                    if cat:
                        purchase_summary["categories"][cat] = purchase_summary["categories"].get(cat, 0) + 1
        except Exception:
            pass

    purchase_summary["total_value"] = round(purchase_summary.get("total_value", 0), 2)
    purchase_summary["branches"] = list(purchase_summary.get("branches", set()))

    # Spend trend — per-year totals (year-over-year auto-fills as older sales
    # files are uploaded) + a monthly breakdown for the latest year with data.
    purchase_trend = {"by_year": {}, "monthly": [], "monthly_year": "", "this_year": 0, "last_year": 0}
    if name:
        try:
            pattern = "^" + r"\s+".join(re.escape(p) for p in name.split() if p) + "$"
            rows = await db[SALES_INVOICES_COL].find(
                {"invoice_no": {"$regex": pattern, "$options": "i"}},
                {"_id": 0, "date": 1, "net_amount": 1, "is_return": 1}
            ).to_list(20000)
            by_year, by_ym = {}, {}
            for r in rows:
                dt = str(r.get("date") or "")
                y, m = dt[:4], dt[5:7]
                v = r.get("net_amount") or 0
                if r.get("is_return"):
                    v = -abs(v)
                if y:
                    by_year[y] = by_year.get(y, 0) + v
                    if m:
                        by_ym.setdefault(y, {})[m] = by_ym.setdefault(y, {}).get(m, 0) + v
            cur_year = (datetime.now(timezone.utc) + timedelta(hours=4)).year
            this_y, last_y = str(cur_year), str(cur_year - 1)
            monthly_year = this_y if by_ym.get(this_y) else (max(by_ym.keys()) if by_ym else this_y)
            purchase_trend = {
                "by_year": {y: round(v, 2) for y, v in sorted(by_year.items())},
                "this_year": round(by_year.get(this_y, 0), 2),
                "last_year": round(by_year.get(last_y, 0), 2),
                "this_year_label": this_y, "last_year_label": last_y,
                "monthly_year": monthly_year,
                "monthly": [{"month": f"{i:02d}", "value": round(by_ym.get(monthly_year, {}).get(f"{i:02d}", 0), 2)} for i in range(1, 13)],
            }
        except Exception:
            pass

    return {
        "contact": contact,
        "leads": linked_leads,
        "activities": activities,
        "purchase_history": purchase_history,
        "purchase_summary": purchase_summary,
        "purchase_trend": purchase_trend,
    }


# ========== BULK IMPORT ==========

def _norm_name(s):
    return re.sub(r"\s+", " ", (s or "").strip()).upper()


import asyncio
_recompute_lock = asyncio.Lock()


async def recompute_contact_purchases(branch_filter=None, names=None):
    """Link the customer master to the sales upload. The sales file's
    **Ledger Name** column (the customer) is stored on each invoice row as
    `ledger_name`; sum each customer's net sales (returns count as negatives)
    and stamp total_value / total_purchases (distinct visit days) /
    last_purchase_date onto the matching contact (exact name match). Falls back
    to the legacy `invoice_no`-as-name behaviour only for old rows that predate
    the ledger_name capture. Serialised via a single-flight lock so overlapping
    triggers (upload + manual Sync) don't race the bulk write. `branch_filter`
    (list) limits the refresh to specific store(s) for store-scoped CRM users.
    pt.281 — `names` (set of ledger names, e.g. the customers in one sales upload)
    makes the refresh INCREMENTAL: only those customers are aggregated (server-side)
    and only their contacts are re-stamped, instead of streaming every sales row and
    every contact through the app (which took minutes on the hosted cluster)."""
    async with _recompute_lock:
        return await _recompute_contact_purchases_inner(branch_filter, names)


def _name_regexes(names):
    """Anchored, case/space-insensitive regexes for a set of customer names."""
    out = []
    for n in names or []:
        nn = _norm_name(n)
        if nn:
            out.append(re.compile(r"^\s*" + r"\s+".join(re.escape(w) for w in nn.split(" ")) + r"\s*$", re.I))
    return out


async def _recompute_contact_purchases_inner(branch_filter=None, names=None):
    from pymongo import UpdateOne
    settings = await get_crm_settings()
    tiers = settings.get("vip_tiers") or DEFAULT_VIP_TIERS
    agg = {}
    rx = _name_regexes(names) if names else None
    if names and not rx:
        return {"contacts_updated": 0, "matched": 0, "unmatched": 0, "tier_upgrades": 0, "total_value": 0, "sales_customers": 0, "incremental": True}
    if rx:
        # Incremental: aggregate ONLY this batch's customers, server-side.
        pipe = [{"$match": {"ledger_name": {"$in": rx}}},
                {"$group": {"_id": {"$toUpper": {"$trim": {"input": "$ledger_name"}}},
                            "val": {"$sum": {"$cond": [{"$eq": ["$is_return", True]}, {"$multiply": [-1, {"$abs": {"$ifNull": ["$net_amount", 0]}}]}, {"$ifNull": ["$net_amount", 0]}]}},
                            "dates": {"$addToSet": "$date"}}}]
        async for g in db[SALES_INVOICES_COL].aggregate(pipe):
            nm = _norm_name(g["_id"])
            if not nm:
                continue
            e = agg.setdefault(nm, {"val": 0.0, "dates": set()})
            e["val"] += g.get("val") or 0
            e["dates"] |= {d for d in (g.get("dates") or []) if d}
    else:
        cur = db[SALES_INVOICES_COL].find({}, {"_id": 0, "invoice_no": 1, "ledger_name": 1, "net_amount": 1, "is_return": 1, "date": 1}).batch_size(20000)
        async for d in cur:
            # Prefer the customer Ledger Name; fall back to invoice_no for legacy rows.
            nm = _norm_name(d.get("ledger_name") or d.get("invoice_no"))
            if not nm:
                continue
            v = d.get("net_amount") or 0
            if d.get("is_return"):
                v = -abs(v)
            e = agg.setdefault(nm, {"val": 0.0, "dates": set()})
            e["val"] += v
            if d.get("date"):
                e["dates"].add(d.get("date"))

    ops, matched, total_val = [], 0, 0.0
    now = _now_iso()
    tier_events = []
    _cq = {}
    if branch_filter:
        from helpers.branch_scope import branch_match_regex
        _cq = {"$or": [{"branch": branch_match_regex(b)} for b in branch_filter]}
    if rx:
        _cq = {"$and": [_cq, {"$or": [{"name": {"$in": rx}}, {"sales_name_aliases": {"$in": rx}}]}]} if _cq else {"$or": [{"name": {"$in": rx}}, {"sales_name_aliases": {"$in": rx}}]}
    async for ct in db[CONTACTS_COL].find(_cq, {"_id": 0, "contact_id": 1, "name": 1, "sales_name_aliases": 1, "vip_tier": 1, "branch": 1}):
        keys = [_norm_name(ct.get("name"))] + [_norm_name(a) for a in (ct.get("sales_name_aliases") or [])]
        val, dates, found = 0.0, set(), False
        for k in keys:
            e = agg.get(k)
            if e:
                found = True
                val += e["val"]
                dates |= e["dates"]
        old_tier = ct.get("vip_tier") or ""
        if found:
            tv = round(val, 2)
            matched += 1
            total_val += tv
            new_tier = _vip_tier_for(tv, tiers)
            if _tier_rank(new_tier, tiers) > _tier_rank(old_tier, tiers):
                tier_events.append({"contact_id": ct["contact_id"], "name": ct.get("name") or "",
                                    "branch": ct.get("branch") or "", "from_tier": old_tier,
                                    "to_tier": new_tier, "value": tv, "at": now, "acknowledged": False})
            ops.append(UpdateOne({"contact_id": ct["contact_id"]}, {"$set": {
                "total_value": tv, "total_purchases": len(dates),
                "last_purchase_date": (max(dates) if dates else ""),
                "purchase_matched": True, "vip_tier": new_tier,
                "purchases_synced_at": now,
            }}))
        else:
            ops.append(UpdateOne({"contact_id": ct["contact_id"]}, {"$set": {
                "total_value": 0, "total_purchases": 0,
                "purchase_matched": False, "vip_tier": "",
                "purchases_synced_at": now,
            }}))
    for i in range(0, len(ops), 500):
        await db[CONTACTS_COL].bulk_write(ops[i:i + 500], ordered=False)
    if tier_events:
        await db[TIER_EVENTS_COL].insert_many(tier_events)
    return {"contacts_updated": len(ops), "matched": matched,
            "unmatched": len(ops) - matched, "tier_upgrades": len(tier_events),
            "total_value": round(total_val, 2), "sales_customers": len(agg), "incremental": bool(rx)}


@router.post("/contacts/recompute-purchases")
async def recompute_purchases(request: Request, data: dict):
    """Admin/CRM manager: re-link customers to sales and refresh purchase totals.
    Store-scoped CRM users refresh only their assigned store(s)."""
    await _deny_store_head(_token_eid(request, str(data.get("employee_id") or "")), "sync purchases")  # pt.395
    scope, branches = await resolve_module_scope(db, str(data.get("employee_id") or ""), "crm")
    if scope == "all":
        return await recompute_contact_purchases()
    if scope == "branch" and branches:
        return await recompute_contact_purchases(branch_filter=branches)
    raise HTTPException(status_code=403, detail="You don't have access to sync purchases")


# ========== UNMATCHED CLEANUP (link customers to sales records) ==========

import difflib
from collections import Counter

_sales_cache = {"at": 0.0, "agg": None, "token_index": None}


async def _sales_name_aggregate():
    """Normalized sales-customer-name → {display, val (net of returns), dates}.
    The sales upload stores the customer name in `invoice_no`. Cached 5 min
    (sales data only changes on upload)."""
    import time
    now = time.time()
    if _sales_cache["agg"] is not None and (now - _sales_cache["at"]) < 300:
        return _sales_cache["agg"], _sales_cache["token_index"]
    agg = {}
    cur = db[SALES_INVOICES_COL].find({}, {"_id": 0, "invoice_no": 1, "net_amount": 1, "is_return": 1, "date": 1})
    async for d in cur:
        raw = (d.get("invoice_no") or "").strip()
        nm = _norm_name(raw)
        if not nm:
            continue
        v = d.get("net_amount") or 0
        if d.get("is_return"):
            v = -abs(v)
        e = agg.setdefault(nm, {"display": raw, "val": 0.0, "dates": set()})
        e["val"] += v
        if d.get("date"):
            e["dates"].add(d.get("date"))
    token_index = {}
    for nm in agg:
        for t in set(tok for tok in nm.split() if len(tok) >= 2):
            token_index.setdefault(t, []).append(nm)
    _sales_cache.update({"at": now, "agg": agg, "token_index": token_index})
    return agg, token_index


def _suggest_sales_matches(contact_name, agg, token_index, top=3, min_pct=60):
    cnm = _norm_name(contact_name)
    if not cnm:
        return []
    ctoks = [t for t in cnm.split() if len(t) >= 2]
    cc = Counter()
    for t in ctoks:
        for nm in token_index.get(t, []):
            cc[nm] += 1
    scored = []
    for nm, _ in cc.most_common(60):
        ratio = difflib.SequenceMatcher(None, cnm, nm).ratio()
        scored.append((ratio, nm))
    scored.sort(reverse=True)
    out = []
    for ratio, nm in scored[:top]:
        pct = round(ratio * 100)
        if pct < min_pct:
            continue
        e = agg[nm]
        out.append({"sales_name": e["display"], "match_pct": pct,
                    "total_value": round(e["val"], 2), "visits": len(e["dates"])})
    return out


async def _assert_contact_in_scope(contact, employee_id):
    scope, branches = await resolve_module_scope(db, str(employee_id or ""), "crm")
    if scope == "all":
        return
    bset = [str(b).upper() for b in (branches or [])]
    if scope == "branch" and (contact.get("branch") or "").upper() in bset:
        return
    if scope == "own" and (contact.get("created_by") or "") == str(employee_id or ""):
        return
    raise HTTPException(status_code=403, detail="You don't have access to this customer")


async def _stamp_one_contact(contact_id):
    """Refresh purchase totals + VIP tier for a single contact (name + aliases).
    Records a tier-upgrade event if linking bumps the customer into a higher tier."""
    agg, _ = await _sales_name_aggregate()
    settings = await get_crm_settings()
    tiers = settings.get("vip_tiers") or DEFAULT_VIP_TIERS
    ct = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0, "name": 1, "sales_name_aliases": 1, "vip_tier": 1, "branch": 1})
    if not ct:
        return None
    keys = [_norm_name(ct.get("name"))] + [_norm_name(a) for a in (ct.get("sales_name_aliases") or [])]
    val, dates, found = 0.0, set(), False
    for k in keys:
        e = agg.get(k)
        if e:
            found = True
            val += e["val"]
            dates |= e["dates"]
    now = _now_iso()
    old_tier = ct.get("vip_tier") or ""
    if found:
        tv = round(val, 2)
        new_tier = _vip_tier_for(tv, tiers)
        upd = {"total_value": tv, "total_purchases": len(dates),
               "last_purchase_date": (max(dates) if dates else ""),
               "purchase_matched": True, "vip_tier": new_tier,
               "purchases_synced_at": now}
        if _tier_rank(new_tier, tiers) > _tier_rank(old_tier, tiers):
            await db[TIER_EVENTS_COL].insert_one({
                "contact_id": contact_id, "name": ct.get("name") or "", "branch": ct.get("branch") or "",
                "from_tier": old_tier, "to_tier": new_tier, "value": tv, "at": now, "acknowledged": False})
    else:
        upd = {"total_value": 0, "total_purchases": 0, "purchase_matched": False,
               "vip_tier": "", "purchases_synced_at": now}
    await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$set": upd})
    return upd


@router.get("/contacts/unmatched")
async def unmatched_contacts(employee_id: str = Query(None), skip: int = 0, limit: int = 25):
    """Customers with no purchase match in the sales upload, each with up to 3
    suggested sales-record matches (fuzzy name similarity) to link their spend."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    and_parts = [
        {"$or": [{"purchase_matched": False}, {"purchase_matched": {"$exists": False}}]},
        {"unmatched_ignored": {"$ne": True}},
    ]
    if sf:
        and_parts.append(sf)
    query = {"$and": and_parts}
    total = await db[CONTACTS_COL].count_documents(query)
    contacts = await db[CONTACTS_COL].find(query, {"_id": 0}).sort([("name", 1), ("contact_id", 1)]).skip(skip).limit(limit).to_list(limit)
    agg, token_index = await _sales_name_aggregate()
    for ct in contacts:
        ct["suggestions"] = _suggest_sales_matches(ct.get("name"), agg, token_index)
    return {"contacts": contacts, "total": total, "skip": skip, "limit": limit}


@router.post("/contacts/{contact_id}/link-sales")
async def link_contact_sales(request: Request, contact_id: str, data: dict):
    """Link an unmatched customer to a sales-record name. mode='alias' keeps the
    real name and adds a hidden sales alias; mode='rename' renames the customer to
    the sales record. Then refreshes that customer's purchase totals + VIP tier."""
    employee_id = str(data.get("employee_id") or "")
    await _deny_store_head(_token_eid(request, employee_id), "link customers to sales")  # pt.395
    sales_name = str(data.get("sales_name") or "").strip()
    mode = str(data.get("mode") or "alias").lower()
    if not sales_name:
        raise HTTPException(status_code=400, detail="sales_name is required")
    ct = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0})
    if not ct:
        raise HTTPException(status_code=404, detail="Contact not found")
    await _assert_contact_in_scope(ct, employee_id)
    if mode == "rename":
        await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$set": {
            "name": sales_name.upper(), "unmatched_ignored": False, "updated_at": _now_iso()}})
    else:
        await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {
            "$addToSet": {"sales_name_aliases": sales_name.upper()},
            "$set": {"unmatched_ignored": False, "updated_at": _now_iso()}})
    upd = await _stamp_one_contact(contact_id)
    return {"success": True, "mode": mode, "sales_name": sales_name.upper(), **(upd or {})}


@router.post("/contacts/{contact_id}/dismiss-unmatched")
async def dismiss_unmatched(request: Request, contact_id: str, data: dict):
    """Hide a customer from the unmatched-cleanup list (no likely sales match)."""
    employee_id = str(data.get("employee_id") or "")
    await _deny_store_head(_token_eid(request, employee_id), "change customer matches")  # pt.395
    ignored = bool(data.get("ignored", True))
    ct = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0})
    if not ct:
        raise HTTPException(status_code=404, detail="Contact not found")
    await _assert_contact_in_scope(ct, employee_id)
    await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$set": {"unmatched_ignored": ignored, "updated_at": _now_iso()}})
    return {"success": True, "ignored": ignored}


@router.post("/contacts/offer-sent")
async def mark_offer_sent(request: Request, data: dict):
    """Mark that a VIP offer was sent to a customer this month (VIP outreach queue)."""
    contact_id = str(data.get("contact_id") or "")
    employee_id = str(data.get("employee_id") or "")
    await _deny_store_head(_token_eid(request, employee_id), "run VIP offers")  # pt.395
    sent = data.get("sent", True)
    if not contact_id:
        raise HTTPException(status_code=400, detail="contact_id is required")
    ct = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0, "branch": 1, "last_offer": 1})
    if not ct:
        raise HTTPException(status_code=404, detail="Contact not found")
    await _assert_contact_in_scope(ct, employee_id)
    if sent:
        u = await db["users"].find_one({"employee_id": employee_id}, {"_id": 0, "name": 1}) or {}
        month = _uae_month()
        prev = ct.get("last_offer") or {}
        rec = {"by": employee_id, "by_name": u.get("name") or employee_id, "at": _now_iso(),
               "month": month, "channel": str(data.get("channel") or "whatsapp"),
               # keep an existing reply mark only if it was for the same month
               "replied": bool(prev.get("replied")) if prev.get("month") == month else False}
        if prev.get("month") == month and prev.get("replied"):
            rec["replied_at"] = prev.get("replied_at")
            rec["replied_by"] = prev.get("replied_by")
        hist = {"at": rec["at"], "by_name": rec["by_name"], "month": month, "channel": rec["channel"], "replied": False}
        await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {
            "$set": {"last_offer": rec},
            "$push": {"offer_history": {"$each": [hist], "$position": 0, "$slice": 60}}})
        return {"offer_sent": True, **rec}
    await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$unset": {"last_offer": ""}})
    return {"offer_sent": False}


@router.post("/contacts/offer-replied")
async def mark_offer_replied(data: dict):
    """Toggle the manual 'customer replied' flag on this month's offer."""
    contact_id = str(data.get("contact_id") or "")
    employee_id = str(data.get("employee_id") or "")
    replied = bool(data.get("replied", True))
    if not contact_id:
        raise HTTPException(status_code=400, detail="contact_id is required")
    ct = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0, "branch": 1, "last_offer": 1, "offer_history": 1})
    if not ct:
        raise HTTPException(status_code=404, detail="Contact not found")
    await _assert_contact_in_scope(ct, employee_id)
    if not ct.get("last_offer"):
        raise HTTPException(status_code=400, detail="No offer has been sent to this customer yet")
    u = await db["users"].find_one({"employee_id": employee_id}, {"_id": 0, "name": 1}) or {}
    upd = {"last_offer.replied": replied}
    if replied:
        upd["last_offer.replied_at"] = _now_iso()
        upd["last_offer.replied_by"] = u.get("name") or employee_id
    await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$set": upd})
    # reflect the reply on the most recent offer_history entry (index 0)
    hist = ct.get("offer_history") or []
    if hist:
        h0 = {**hist[0], "replied": replied}
        if replied:
            h0["replied_at"] = _now_iso()
        await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$set": {"offer_history.0": h0}})
    return {"success": True, "replied": replied}


@router.get("/offer-campaign")
async def offer_campaign(employee_id: str = Query(None), month: str = Query(None)):
    """VIP offer campaign log for a month: who was messaged (by whom), who replied,
    and who is still pending — so no VIP is messaged twice."""
    if not month:
        month = _uae_month()
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    q = {"vip_tier": {"$nin": ["", None]}}
    if sf:
        q = {"$and": [q, sf]}
    vips = await db[CONTACTS_COL].find(q, {"_id": 0, "contact_id": 1, "name": 1, "phone": 1,
                                          "branch": 1, "vip_tier": 1, "total_value": 1, "last_offer": 1}).to_list(2000)
    sent, replied, pending = [], [], []
    for c in vips:
        lo = c.get("last_offer") or {}
        if lo.get("month") == month:
            c["offer"] = lo
            (replied if lo.get("replied") else sent).append(c)
        else:
            pending.append(c)
    return {"month": month, "vip_total": len(vips),
            "sent_count": len(sent) + len(replied), "replied_count": len(replied), "pending_count": len(pending),
            "sent": sent, "replied": replied, "pending": pending}


@router.get("/campaign-analytics")
async def campaign_analytics(employee_id: str = Query(None), months: int = Query(12)):
    """Per-month VIP offer campaign analytics — reply-rate + revenue by month, so a
    manager can see which months' campaigns landed best. Driven by each VIP's
    `offer_history` (+ `last_offer`); revenue = net sales (from sales_invoices) that
    the messaged VIPs made during that same campaign month."""
    from collections import defaultdict
    months = max(1, min(24, int(months or 12)))
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    q = {"vip_tier": {"$nin": ["", None]}}
    if sf:
        q = {"$and": [q, sf]}
    vips = await db[CONTACTS_COL].find(q, {"_id": 0, "contact_id": 1, "name": 1,
                                           "last_offer": 1, "offer_history": 1}).to_list(5000)
    msg = defaultdict(set)          # month -> set(contact_id) messaged
    rep = defaultdict(set)          # month -> set(contact_id) replied
    names_by_month = defaultdict(set)   # month -> set(normalized customer name)
    for c in vips:
        cid = c.get("contact_id")
        nm = _norm_name(c.get("name"))
        entries = list(c.get("offer_history") or [])
        lo = c.get("last_offer") or {}
        if lo.get("month"):
            entries.append(lo)
        for e in entries:
            m = e.get("month")
            if not m:
                continue
            msg[m].add(cid)
            names_by_month[m].add(nm)
            if e.get("replied"):
                rep[m].add(cid)
    # Keep the most recent `months` campaign months that actually have activity.
    active_months = sorted(msg.keys(), reverse=True)[:months]
    month_set = set(active_months)
    # Revenue: single scan of sales_invoices, summing net sales of targeted VIPs
    # whose invoice month == the campaign month they were messaged in.
    revenue = defaultdict(float)
    if month_set:
        cur = db[SALES_INVOICES_COL].find({}, {"_id": 0, "invoice_no": 1, "net_amount": 1,
                                               "is_return": 1, "date": 1})
        async for d in cur:
            m = str(d.get("date") or "")[:7]
            if m not in month_set:
                continue
            if _norm_name(d.get("invoice_no")) not in names_by_month.get(m, ()):
                continue
            v = d.get("net_amount") or 0
            revenue[m] += (-v if d.get("is_return") else v)
    rows = []
    for m in sorted(active_months):  # chronological for the chart/table
        messaged = len(msg[m])
        replied = len(rep[m])
        rows.append({
            "month": m,
            "messaged": messaged,
            "replied": replied,
            "reply_rate": round(replied / messaged * 100, 1) if messaged else 0.0,
            "revenue": round(revenue.get(m, 0.0), 2),
        })
    tot_msg = sum(r["messaged"] for r in rows)
    tot_rep = sum(r["replied"] for r in rows)
    return {
        "months": rows,
        "total_messaged": tot_msg,
        "total_replied": tot_rep,
        "overall_reply_rate": round(tot_rep / tot_msg * 100, 1) if tot_msg else 0.0,
        "total_revenue": round(sum(r["revenue"] for r in rows), 2),
    }


@router.post("/contacts/auto-link")
async def auto_link_strong_matches(data: dict):
    """Bulk-link every unmatched customer whose top fuzzy sales suggestion meets a
    confidence threshold (default 90%). preview=True returns the count + a sample
    without writing; otherwise links them (alias mode) and refreshes tiers."""
    employee_id = str(data.get("employee_id") or "")
    preview = bool(data.get("preview", False))
    try:
        threshold = int(data.get("threshold") or 90)
    except (TypeError, ValueError):
        threshold = 90
    threshold = max(70, min(100, threshold))
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    if scope != "all" and preview is False:
        # branch/own users can auto-link only within their scope; still allowed
        pass
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    and_parts = [
        {"$or": [{"purchase_matched": False}, {"purchase_matched": {"$exists": False}}]},
        {"unmatched_ignored": {"$ne": True}},
    ]
    if sf:
        and_parts.append(sf)
    query = {"$and": and_parts}
    agg, token_index = await _sales_name_aggregate()
    settings = await get_crm_settings()
    tiers = settings.get("vip_tiers") or DEFAULT_VIP_TIERS
    matches, sample = [], []
    async for ct in db[CONTACTS_COL].find(query, {"_id": 0, "contact_id": 1, "name": 1, "vip_tier": 1, "branch": 1}):
        sugg = _suggest_sales_matches(ct.get("name"), agg, token_index, top=1, min_pct=threshold)
        if sugg:
            matches.append((ct, sugg[0]))
            if len(sample) < 12:
                sample.append({"name": ct.get("name"), "sales_name": sugg[0]["sales_name"],
                               "match_pct": sugg[0]["match_pct"], "total_value": sugg[0]["total_value"]})
    if preview:
        return {"preview": True, "threshold": threshold, "count": len(matches), "sample": sample}
    from pymongo import UpdateOne
    ops, events, now = [], [], _now_iso()
    for ct, s in matches:
        e = agg.get(_norm_name(s["sales_name"]))
        if not e:
            continue
        tv = round(e["val"], 2)
        new_tier = _vip_tier_for(tv, tiers)
        old_tier = ct.get("vip_tier") or ""
        ops.append(UpdateOne({"contact_id": ct["contact_id"]}, {
            "$addToSet": {"sales_name_aliases": s["sales_name"].upper()},
            "$set": {"total_value": tv, "total_purchases": len(e["dates"]),
                     "last_purchase_date": (max(e["dates"]) if e["dates"] else ""),
                     "purchase_matched": True, "vip_tier": new_tier,
                     "unmatched_ignored": False, "purchases_synced_at": now, "updated_at": now}}))
        if _tier_rank(new_tier, tiers) > _tier_rank(old_tier, tiers):
            events.append({"contact_id": ct["contact_id"], "name": ct.get("name") or "", "branch": ct.get("branch") or "",
                           "from_tier": old_tier, "to_tier": new_tier, "value": tv, "at": now, "acknowledged": False})
    for i in range(0, len(ops), 500):
        await db[CONTACTS_COL].bulk_write(ops[i:i + 500], ordered=False)
    if events:
        await db[TIER_EVENTS_COL].insert_many(events)
    return {"preview": False, "threshold": threshold, "linked": len(ops), "tier_upgrades": len(events)}


@router.get("/tier-changes")
async def tier_changes(employee_id: str = Query(None), limit: int = 50):
    """Recent unacknowledged VIP/Elite tier upgrades (privacy-scoped by store)."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    q = {"acknowledged": {"$ne": True}}
    if scope == "branch" and branches:
        q["branch"] = {"$in": list(branches)}
    elif scope == "own":
        q["_never_"] = True  # own-scope users don't get store-wide tier alerts
    events = await db[TIER_EVENTS_COL].find(q, {"_id": 0}).sort([("at", -1)]).limit(limit).to_list(limit)
    # tag each event with an id for ack (use contact_id + at as stable key)
    for e in events:
        e["event_key"] = f"{e.get('contact_id')}|{e.get('at')}"
    return {"changes": events, "total": len(events)}


@router.post("/tier-changes/ack")
async def ack_tier_changes(data: dict):
    """Acknowledge/dismiss tier-change alerts (one via event_key, or all=true)."""
    employee_id = str(data.get("employee_id") or "")
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    match = {"acknowledged": {"$ne": True}}
    if scope == "branch" and branches:
        match["branch"] = {"$in": list(branches)}
    if data.get("all"):
        res = await db[TIER_EVENTS_COL].update_many(match, {"$set": {"acknowledged": True}})
        return {"success": True, "acknowledged": res.modified_count}
    key = str(data.get("event_key") or "")
    if "|" in key:
        cid, at = key.split("|", 1)
        match["contact_id"] = cid
        match["at"] = at
        await db[TIER_EVENTS_COL].update_many(match, {"$set": {"acknowledged": True}})
    return {"success": True}


@router.post("/contacts/{contact_id}/followup")
async def log_contact_followup(contact_id: str, data: dict):
    """Log a follow-up note (+ optional reminder date) on a customer, e.g. from a
    spend-milestone nudge."""
    employee_id = str(data.get("employee_id") or "")
    note = str(data.get("note") or "").strip()
    date = str(data.get("date") or "").strip()  # YYYY-MM-DD (optional)
    if not note:
        raise HTTPException(status_code=400, detail="A follow-up note is required")
    ct = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0, "branch": 1})
    if not ct:
        raise HTTPException(status_code=404, detail="Contact not found")
    await _assert_contact_in_scope(ct, employee_id)
    u = await db["users"].find_one({"employee_id": employee_id}, {"_id": 0, "name": 1}) or {}
    rec = {"note": note, "date": date, "by": employee_id, "by_name": u.get("name") or employee_id, "at": _now_iso()}
    await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {
        "$push": {"followups": {"$each": [rec], "$position": 0, "$slice": 50}},
        "$set": {"next_followup": date or "", "updated_at": _now_iso()}})
    return {"success": True, **rec}


@router.get("/followups-due")
async def followups_due(employee_id: str = Query(None), limit: int = 100):
    """Today's & overdue follow-up reminders (privacy-scoped) — dashboard to-do."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    today = _uae_now().strftime("%Y-%m-%d")
    q = {"next_followup": {"$nin": ["", None], "$lte": today}}
    if sf:
        q = {"$and": [q, sf]}
    items = []
    async for ct in db[CONTACTS_COL].find(q, {"_id": 0, "contact_id": 1, "name": 1, "phone": 1,
                                              "branch": 1, "next_followup": 1, "followups": 1,
                                              "total_value": 1, "vip_tier": 1}).sort([("next_followup", 1)]).limit(limit):
        fups = ct.pop("followups", None) or []
        ct["note"] = (fups[0].get("note") if fups else "") or ""
        ct["overdue"] = ct.get("next_followup", "") < today
        items.append(ct)
    return {"due": items, "total": len(items), "today": today}


@router.post("/contacts/{contact_id}/followup-done")
async def complete_followup(contact_id: str, data: dict):
    """Mark a follow-up complete — clears the reminder date."""
    employee_id = str(data.get("employee_id") or "")
    ct = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0, "branch": 1})
    if not ct:
        raise HTTPException(status_code=404, detail="Contact not found")
    await _assert_contact_in_scope(ct, employee_id)
    await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$set": {"next_followup": "", "updated_at": _now_iso()}})
    return {"success": True}




@router.get("/milestones")
async def spend_milestones(employee_id: str = Query(None), limit: int = 200):
    """Customers within `milestone_gap` AED of their next VIP tier — nudge the
    team to encourage one more purchase (privacy-scoped)."""
    settings = await get_crm_settings()
    tiers = sorted(settings.get("vip_tiers") or DEFAULT_VIP_TIERS, key=lambda t: t.get("min_value") or 0)
    gap = settings.get("milestone_gap") or DEFAULT_MILESTONE_GAP
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    q = {"total_value": {"$gt": 0}}
    # pt.413 — only rows that can possibly be within `gap` of a tier (was a full scan incl. every followups array → 30 s)
    _mins = [t.get("min_value") or 0 for t in tiers if (t.get("min_value") or 0) > 0]
    if _mins:
        q = {"$and": [q, {"$or": [{"total_value": {"$gte": m - gap, "$lt": m}} for m in _mins]}]}
    if sf:
        q = {"$and": [q, sf]}
    items = []
    async for ct in db[CONTACTS_COL].find(q, {"_id": 0, "contact_id": 1, "name": 1, "phone": 1,
                                              "branch": 1, "total_value": 1, "vip_tier": 1, "nationality": 1,
                                              "next_followup": 1, "followups": {"$slice": 1}}):
        tv = ct.get("total_value") or 0
        nxt = next((t for t in tiers if (t.get("min_value") or 0) > tv), None)
        if not nxt:
            continue
        gapv = round((nxt["min_value"] or 0) - tv, 2)
        if 0 < gapv <= gap:
            ct["current_tier"] = ct.get("vip_tier") or ""
            ct["next_tier"] = nxt["label"]
            ct["next_tier_min"] = nxt["min_value"]
            ct["gap"] = gapv
            fups = ct.pop("followups", None) or []
            ct["last_followup"] = fups[0] if fups else None
            ct["has_followup"] = bool(fups)
            items.append(ct)
    items.sort(key=lambda x: x["gap"])
    return {"milestones": items[:limit], "total": len(items), "gap": gap}


@router.get("/vip-leaderboard")
async def vip_leaderboard(employee_id: str = Query(None), month: str = Query(None)):
    """Per-store VIP customer leaderboard: all-time VIP/Elite counts + value, plus
    'new-active' VIPs whose most recent purchase falls in the selected month."""
    scope, branches = await resolve_module_scope(db, employee_id, "crm")
    sf = build_scope_filter(scope, branches, employee_id, ["created_by"]) or {}
    q = {"vip_tier": {"$nin": ["", None]}}
    if sf:
        q = {"$and": [q, sf]}
    if not month:
        now = datetime.now(timezone.utc) + timedelta(hours=4)
        month = f"{now.year}-{now.month:02d}"
    stores = {}
    async for ct in db[CONTACTS_COL].find(q, {"_id": 0, "branch": 1, "vip_tier": 1, "total_value": 1, "last_purchase_date": 1}):
        b = (ct.get("branch") or "—")
        s = stores.setdefault(b, {"branch": b, "vip_count": 0, "elite_count": 0, "total_value": 0.0, "month_count": 0})
        s["vip_count"] += 1
        s["total_value"] += ct.get("total_value") or 0
        if (ct.get("vip_tier") or "").lower() == "elite":
            s["elite_count"] += 1
        if str(ct.get("last_purchase_date") or "")[:7] == month:
            s["month_count"] += 1
    rows = sorted(stores.values(), key=lambda x: (-x["month_count"], -x["vip_count"]))
    for r in rows:
        r["total_value"] = round(r["total_value"], 2)
    return {"month": month, "stores": rows,
            "total_vips": sum(r["vip_count"] for r in rows),
            "total_new_month": sum(r["month_count"] for r in rows)}


@router.post("/import/contacts")
async def bulk_import_contacts(request: Request, file: UploadFile = File(...), created_by: str = Query(""),
                               branch: str = Query(""), source_month: str = Query(""),
                               replace: bool = Query(False), dry_run: bool = Query(False),
                               branch_from_file: bool = Query(False)):
    """Import customers from Excel/CSV (branch-wise monthly uploads).
    `dry_run=true` (pt.394) runs the full matching but writes NOTHING — returns the
    new / refreshed / unchanged counts and samples so the uploader can confirm first.
    Understands the Safari master layout (Name, Contact, Email ID, Identity No.,
    National ID, Trade No., Special Day, DOB, Customer Type, City, Country,
    Nationality, Billing Address, State, Nominee). Phones are auto-cleaned and
    a Special Day that merely duplicates the DOB is ignored.
    pt.393 — MERGE by default: every upload is matched to the directory by phone OR
    Identity/National ID; new customers are added, REPEATED customers are kept and
    only refreshed where the file has newer / missing details (email, DOB, IDs,
    address, type …) — reported as 'updated' or 'unchanged'. Nothing is removed,
    so the file can cover any date range (daily, weekly, 10-daily, one-off).
    pt.413 — a combined all-stores file is segregated by its Branch / Store column
    (`branch_from_file=true`, or any row whose branch column names a known store);
    repeated customers are also recognised by name + DOB, and — when a row has no
    phone / ID at all — by the same name in the same store, so re-uploads never
    duplicate them. Phones: 971… → +971…, bare 10-digit Indian mobiles → +91….
    Only when `replace=true` AND a branch is given is that store's list wiped first
    (for a corrected master file)."""
    import openpyxl
    import csv

    await _require_uploader(_token_eid(request, created_by), "import customers")  # pt.395 — 007 / 107 / Bimal / Akhil (+ admins) only, by TOKEN
    # pt.142 — store-scoped CRM users may import only into their own store.
    from helpers.branch_scope import normalize_branch
    _scope, _branches = await resolve_module_scope(db, created_by, "crm")
    _allowed = None
    if _scope == "branch":
        _allowed = {normalize_branch(b) for b in (_branches or [])}
        if not branch and not branch_from_file:
            raise HTTPException(status_code=400, detail="Select your store before importing")
        if branch and normalize_branch(branch) not in _allowed:
            raise HTTPException(status_code=403, detail="You can only import into your own store")
    if not branch and not branch_from_file:
        raise HTTPException(status_code=400, detail="Select a store, or choose 'All stores — use the Branch column in the file'")
    # pt.413 — known stores for the per-row Branch / Store column
    _known_branches = {normalize_branch(b) for b in await db["sales_invoices"].distinct("branch") if b}
    _known_branches |= {normalize_branch(b.get("branch_id") or "") for b in await db["branches"].find({}, {"_id": 0, "branch_id": 1}).to_list(100) if b.get("branch_id")}
    _known_branches.discard("")
    _known_branches.discard("HO")
    # pt.413 — prefer the spelling the sales upload uses (e.g. MEENA BAZAR over MEENABAZAR, SILVER - MUSAFFAH over SILVER-MUSSAFAH)
    _sales_branches = {normalize_branch(b) for b in await db["sales_invoices"].distinct("branch") if b}
    _contact_branches = {normalize_branch(b) for b in await db[CONTACTS_COL].distinct("branch") if b}
    _known_sorted = sorted(_known_branches, key=lambda k: (k not in _sales_branches, k not in _contact_branches, k))

    def _store_from_cell(raw: str) -> str:
        """'Meenabazar' / 'Silver Musaffah' / 'Al Quoz' → the known store id (compact, spelling-folded compare;
        the spelling already used by sales / existing customers wins over duplicate master entries)."""
        c = _branch_compact(raw)
        if not c:
            return ""
        for k in _known_sorted:
            if _branch_compact(k) == c:
                return k
        nb = normalize_branch(raw)
        if nb in _known_branches:
            return nb
        for k in _known_sorted:
            kc = _branch_compact(k)
            if kc and len(c) >= 4 and (kc in c or c in kc):
                return k
        return ""

    content = await file.read()
    now = datetime.now(timezone.utc).isoformat()
    rows = []

    def _is_header_row(cells):
        """True when a row carries the real column headings (KYC exports prefix
        several title/branch rows before the actual header)."""
        low = {str(c or "").strip().lower() for c in cells}
        known = {"contact", "email id", "email", "identity no.", "identity no",
                 "national id", "dob", "date of birth", "customer type",
                 "phone", "mobile", "special day", "nationality", "branch", "store", "showroom"}
        return "name" in low and bool(low & known)

    filename = (file.filename or "").lower()
    if filename.endswith(".xlsx") or filename.endswith(".xls"):
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        headers = []
        header_found = False
        for row in ws.iter_rows(values_only=True):
            if not header_found:
                # Skip leading title/branch rows until we hit the real header.
                if _is_header_row(row):
                    headers = [str(c or "").strip().lower() for c in row]
                    header_found = True
                continue
            if not any(v not in (None, "") for v in row):
                continue
            d = {}
            for j, val in enumerate(row):
                if j < len(headers) and headers[j]:
                    d[headers[j]] = "" if val is None else str(val).strip()
            rows.append(d)
        wb.close()
    elif filename.endswith(".csv"):
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in row.items()})
    else:
        raise HTTPException(status_code=400, detail="Unsupported file format. Use .xlsx or .csv")

    def pick(row, *aliases):
        for a in aliases:
            if a in row and str(row[a]).strip():
                return str(row[a]).strip()
        return ""

    # Replace mode: wipe this store's existing customers first so a corrected
    # file can be re-uploaded cleanly (avoids the "rows already exist" wall).
    br = normalize_branch(branch) if branch else ""
    replaced_count = 0
    if replace and br and not branch_from_file:
        if dry_run:
            replaced_count = await db[CONTACTS_COL].count_documents({"branch": br})
        else:
            rdel = await db[CONTACTS_COL].delete_many({"branch": br})
            replaced_count = rdel.deleted_count
    else:
        replace = False

    # Preload existing dedupe keys once (customer is unique across the directory) — with the fields we may refresh.
    MERGE_FIELDS = ("email", "dob", "dob_md", "special_day", "special_day_md", "identity_no", "national_id", "trade_no", "nominee",
                    "address", "city", "state", "country", "nationality", "customer_type", "first_name", "last_name", "gender")
    existing_phones, existing_ids, existing_name_dob, existing_name_branch = {}, {}, {}, {}
    _exist_q = {"branch": {"$ne": br}} if (dry_run and replace and br) else {}  # preview of replace: that store's list would be gone
    field_changes: dict = {}
    async for c in db[CONTACTS_COL].find(_exist_q, {"_id": 0, "contact_id": 1, "phone": 1, "phone_norm": 1, "branch": 1, "name": 1, "category": 1, **{k: 1 for k in MERGE_FIELDS}}):
        if c.get("phone_norm"):
            existing_phones[c["phone_norm"]] = c
        for k in ("identity_no", "national_id"):
            if c.get(k):
                existing_ids[str(c[k]).strip()] = c
        nk = _name_key(c.get("name"))
        if nk:
            if c.get("dob"):
                existing_name_dob.setdefault((nk, str(c["dob"])[:10]), c)
            existing_name_branch.setdefault((nk, normalize_branch(c.get("branch") or "")), c)

    to_insert, existing_hits, invalid = [], [], 0
    merge_ops, updated_names, unchanged_count = [], [], 0
    seen_phones, seen_ids, seen_name_dob, seen_name_branch = set(), set(), set(), set()
    phone_missing = 0
    unknown_store, unknown_stores = 0, {}   # pt.413 — rows whose Branch / Store cell names no known store
    by_branch: dict = {}
    report = []  # per-row outcomes for the downloadable duplicate/skip report

    def _tally(b, k):
        by_branch.setdefault(b or "—", {"new": 0, "updated": 0, "unchanged": 0, "skipped": 0})[k] += 1

    for i, row in enumerate(rows):
        name = pick(row, "name", "customer name", "full name").upper().strip()
        first = pick(row, "first name", "first_name")
        last = pick(row, "last name", "last_name")
        if not name:
            name = (first + " " + last).upper().strip()
        if not name:
            invalid += 1
            report.append({"row": i + 1, "name": "", "phone": "", "identity_no": "", "national_id": "", "status": "Skipped", "reason": "Missing customer name"})
            continue
        # pt.413 — segregate by the row's Branch / Store column when it names a known store; else the selected store
        row_br_raw = pick(row, "branch", "store", "store name", "branch name", "showroom", "outlet", "location", "shop")
        row_br = _store_from_cell(row_br_raw) if row_br_raw else ""
        row_branch = row_br or br
        if not row_branch:
            unknown_store += 1
            unknown_stores[row_br_raw or "(blank)"] = unknown_stores.get(row_br_raw or "(blank)", 0) + 1
            report.append({"row": i + 1, "name": name, "phone": "", "identity_no": "", "national_id": "", "status": "Skipped",
                           "reason": ("Unknown store '%s' in the Branch column" % row_br_raw) if row_br_raw else "No store in the Branch column"})
            _tally("—", "skipped")
            continue
        if _allowed is not None and row_branch not in _allowed:
            invalid += 1
            report.append({"row": i + 1, "name": name, "phone": "", "identity_no": "", "national_id": "", "status": "Skipped", "reason": f"{row_branch} is outside your store scope"})
            _tally(row_branch, "skipped")
            continue
        mapped = {
            "name": name, "first_name": first, "last_name": last,
            "phone": pick(row, "contact", "phone", "mobile", "phone number", "mobile number"),
            "email": pick(row, "email id", "email", "email address"),
            "identity_no": pick(row, "identity no.", "identity no", "identity number", "emirates id", "eid"),
            "national_id": pick(row, "national id", "national_id"),
            "trade_no": pick(row, "trade no.", "trade no", "trade license", "trade_no"),
            "special_day": pick(row, "special day", "anniversary", "special_day"),
            "dob": pick(row, "dob", "date of birth", "birthday", "birth date"),
            "customer_type": pick(row, "customer type", "customer_type", "type"),
            "city": pick(row, "city", "town"),
            "country": pick(row, "country"),
            "nationality": pick(row, "nationality"),
            "gender": pick(row, "gender", "sex", "title", "salutation"),
            "billing_address": pick(row, "billing address", "address", "billing_address"),
            "state": pick(row, "state", "emirate", "region"),
            "nominee": pick(row, "nominee"),
        }
        extra = _contact_fields_from(mapped)
        pn, idn, nid = extra["phone_norm"], extra["identity_no"], extra["national_id"]
        id_keys = [x for x in (idn, nid) if x]
        nk = _name_key(name)
        dob_key = (nk, str(extra.get("dob") or "")[:10]) if nk and extra.get("dob") else None
        nb_key = (nk, row_branch) if nk else None
        report_row = {"row": i + 1, "name": name, "branch": row_branch, "phone": mapped.get("phone", ""),
                      "cleaned_phone": extra["phone"], "identity_no": idn, "national_id": nid}

        dupe_reason, match = "", None
        if pn and pn in existing_phones:
            dupe_reason, match = "Already in directory (phone)", existing_phones[pn]
        elif pn and pn in seen_phones:
            dupe_reason = "Duplicate phone within this file"
        elif any(k in existing_ids for k in id_keys):
            dupe_reason = "Already in directory (Identity/National ID)"
            match = next(existing_ids[k] for k in id_keys if k in existing_ids)
        elif any(k in seen_ids for k in id_keys):
            dupe_reason = "Duplicate Identity/National ID within this file"
        elif dob_key and dob_key in existing_name_dob:
            dupe_reason, match = "Already in directory (same name + date of birth)", existing_name_dob[dob_key]
        elif dob_key and dob_key in seen_name_dob:
            dupe_reason = "Duplicate name + date of birth within this file"
        elif not pn and not id_keys and nb_key and nb_key in existing_name_branch:
            dupe_reason, match = "Already in directory (same name in this store, no phone/ID to compare)", existing_name_branch[nb_key]
        elif not pn and not id_keys and nb_key and nb_key in seen_name_branch:
            dupe_reason = "Duplicate name within this file (no phone/ID)"
        if dupe_reason:
            existing_hits.append(name)
            if match:
                # MERGE: fill blanks / refresh changed details on the existing customer — never drop them
                patch = {}
                for k in MERGE_FIELDS:
                    nv = extra.get(k) if k in extra else mapped.get(k)
                    if nv and str(nv).strip() and str(nv).strip() != str(match.get(k) or "").strip():
                        patch[k] = str(nv).strip() if not isinstance(nv, str) else nv
                if mapped.get("customer_type") and (match.get("category") or "") != mapped["customer_type"]:
                    patch["category"] = mapped["customer_type"]
                if row_branch and not match.get("branch"):
                    patch["branch"] = row_branch
                if extra["phone"] and pn and pn != (match.get("phone_norm") or ""):
                    # matched by ID / name+DOB with a NEW number → take it, keep the old one on record
                    patch["phone"], patch["phone_norm"] = extra["phone"], pn
                    if match.get("phone"):
                        patch["previous_phone"] = match["phone"]
                    existing_phones[pn] = match
                if patch:
                    for k in patch:
                        if k not in ("dob_md", "special_day_md", "category", "phone_norm", "previous_phone"):
                            field_changes[k] = field_changes.get(k, 0) + 1
                    patch["updated_at"] = now
                    patch["last_import_at"] = now
                    patch["last_import_by"] = created_by
                    merge_ops.append(UpdateOne({"contact_id": match["contact_id"]}, {"$set": patch}))
                    updated_names.append(name)
                    _tally(normalize_branch(match.get("branch") or row_branch), "updated")
                    report.append({**report_row, "status": "Updated", "reason": dupe_reason + " — refreshed: " + ", ".join(k for k in patch if k not in ("updated_at", "last_import_at", "last_import_by", "phone_norm"))})
                else:
                    unchanged_count += 1
                    merge_ops.append(UpdateOne({"contact_id": match["contact_id"]}, {"$set": {"last_import_at": now}}))
                    _tally(normalize_branch(match.get("branch") or row_branch), "unchanged")
                    report.append({**report_row, "status": "Unchanged", "reason": dupe_reason})
            else:
                _tally(row_branch, "skipped")
                report.append({**report_row, "status": "Skipped", "reason": dupe_reason})
            continue

        if not extra["phone"]:
            phone_missing += 1
            report.append({**report_row, "status": "Imported", "reason": "No valid phone number"})
        else:
            report.append({**report_row, "status": "New", "reason": "New customer" + (" (DOB " + extra["dob"] + ")" if extra.get("dob") else "")})

        if pn:
            seen_phones.add(pn)
        for k in id_keys:
            seen_ids.add(k)
        if dob_key:
            seen_name_dob.add(dob_key)
        if nb_key:
            seen_name_branch.add(nb_key)
        _tally(row_branch, "new")

        contact = {
            "contact_id": f"C-{int(datetime.now(timezone.utc).timestamp()*1000)}-{i}",
            "name": name,
            "category": mapped.get("customer_type") or "Individual",
            "branch": row_branch,
            "source_month": source_month or "",
            "notes": "", "tags": [],
            "total_purchases": 0, "total_value": 0, "last_purchase_date": None,
            "created_by": created_by, "created_at": now, "updated_at": now,
            **extra,
        }
        to_insert.append(contact)

    created = 0
    errors = []
    updated = 0
    purchases = {}
    if dry_run:
        created, updated = len(to_insert), len(updated_names)
        return {
            "dry_run": True, "created": created, "updated": updated, "unchanged": unchanged_count,
            "new_sample": [c["name"] for c in to_insert[:25]], "updated_sample": updated_names[:25],
            "field_changes": field_changes,
            "mode": "replace" if (replace and br) else "merge",
            "skipped": len(existing_hits) + invalid + unknown_store, "existing": len(existing_hits), "existing_sample": existing_hits[:25],
            "invalid": invalid, "phone_missing": phone_missing, "replaced": replaced_count,
            "report": report[:5000], "errors": [], "total_rows": len(rows), "branch": br,
            "branch_from_file": branch_from_file, "by_branch": by_branch, "known_branches": sorted(_known_branches), "unknown_store": unknown_store, "unknown_stores": unknown_stores,
        }
    for start in range(0, len(to_insert), 500):
        chunk = to_insert[start:start + 500]
        try:
            await db[CONTACTS_COL].insert_many(chunk, ordered=False)
            created += len(chunk)
        except Exception as e:
            errors.append(str(e)[:200])
    for start in range(0, len(merge_ops), 500):
        try:
            res = await db[CONTACTS_COL].bulk_write(merge_ops[start:start + 500], ordered=False)
            updated += res.modified_count
        except Exception as e:
            errors.append("merge: " + str(e)[:200])
    updated = min(len(updated_names), updated) if updated_names else 0

    # Link newly-imported customers to their sales history (purchase totals).
    try:
        purchases = await recompute_contact_purchases()
    except Exception as e:
        errors.append("purchase-sync: " + str(e)[:150])

    # pt.389 — remember every customer upload so the CRM page can answer "when was the data last uploaded?"
    try:
        _by = await db.users.find_one({"employee_id": created_by}, {"_id": 0, "name": 1}) if created_by else None
        await db["crm_import_log"].insert_one({
            "at": datetime.now(timezone.utc).isoformat(), "by": created_by or "", "by_name": (_by or {}).get("name") or "",
            "branch": br or ("ALL" if branch_from_file else ""), "source_month": source_month or "", "file_name": file.filename or "", "kind": "contacts",
            "total_rows": len(rows), "created": created, "replaced": replaced_count, "existing": len(existing_hits),
            "updated": updated, "unchanged": unchanged_count, "mode": "replace" if (replace and br) else "merge",
            "invalid": invalid, "phone_missing": phone_missing, "errors": len(errors),
            "by_branch": by_branch, "branch_from_file": branch_from_file, "unknown_store": unknown_store,
        })
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("crm import log failed: %s", e)

    return {
        "dry_run": False,
        "created": created,
        "updated": updated,
        "unchanged": unchanged_count,
        "field_changes": field_changes,
        "updated_sample": updated_names[:25],
        "mode": "replace" if (replace and br) else "merge",
        "skipped": len(existing_hits) + invalid + unknown_store,
        "existing": len(existing_hits),
        "existing_sample": existing_hits[:25],
        "invalid": invalid,
        "phone_missing": phone_missing,
        "replaced": replaced_count,
        "report": report[:5000],
        "errors": errors,
        "total_rows": len(rows),
        "branch": br,
        "branch_from_file": branch_from_file, "by_branch": by_branch, "unknown_store": unknown_store, "unknown_stores": unknown_stores,
        "purchases_matched": purchases.get("matched", 0),
    }


@router.post("/maintenance/reclean-phones")
async def crm_reclean_phones(request: Request, created_by: str = Query(""), dry_run: bool = Query(True)):
    """pt.413 — re-run the phone cleaner over the directory (e.g. '+9710 5x…' trunk zeros, bare Indian 10-digit
    numbers → +91). Matching keys (last 9 digits) are unaffected. dry_run=true only reports."""
    await _require_uploader(_token_eid(request, created_by), "re-clean customer phones")
    changes, sample = [], []
    async for c in db[CONTACTS_COL].find({"phone": {"$nin": ["", None]}}, {"_id": 0, "contact_id": 1, "phone": 1, "phone_norm": 1}):
        new = _clean_phone(c.get("phone"))
        if new and new != c.get("phone"):
            changes.append(UpdateOne({"contact_id": c["contact_id"]}, {"$set": {"phone": new, "phone_norm": _norm_phone(new), "updated_at": datetime.now(timezone.utc).isoformat()}}))
            if len(sample) < 30:
                sample.append({"from": c.get("phone"), "to": new})
    modified = 0
    if changes and not dry_run:
        for start in range(0, len(changes), 500):
            res = await db[CONTACTS_COL].bulk_write(changes[start:start + 500], ordered=False)
            modified += res.modified_count
    return {"dry_run": dry_run, "would_change": len(changes), "modified": modified, "sample": sample}


@router.get("/import/history")
async def crm_import_history(request: Request, limit: int = Query(10, ge=1, le=100)):
    """pt.389 — last customer uploads overall + per store, so uploaders know how fresh the CRM data is.
    Scoped like the rest of CRM: all-access roles see everything, store-scoped users their stores, others 403."""
    from helpers.session_auth import current_actor
    me = current_actor(request)
    scope, branches = await resolve_module_scope(db, str(me.get("employee_id") or ""), "crm")
    if scope == "own":
        raise HTTPException(status_code=403, detail="CRM access required")
    q: dict = {"kind": "contacts"}
    cq: dict = {}
    if scope == "branch":
        q["branch"] = {"$in": [b.upper() for b in (branches or [])]}
        cq["branch"] = q["branch"]
    recent = [r async for r in db["crm_import_log"].find(q, {"_id": 0}).sort("at", -1).limit(limit)]
    per_branch = {}
    async for r in db["crm_import_log"].aggregate([{"$match": {**q, "branch": {**({"$ne": ""} if scope != "branch" else q["branch"])}}}, {"$sort": {"at": -1}},
                                                     {"$group": {"_id": "$branch", "at": {"$first": "$at"}, "by": {"$first": "$by"}, "by_name": {"$first": "$by_name"},
                                                                 "created": {"$first": "$created"}, "source_month": {"$first": "$source_month"}, "uploads": {"$sum": 1}}}]):
        per_branch[r["_id"]] = {k: v for k, v in r.items() if k != "_id"}
    now = datetime.now(timezone.utc)
    last = recent[0] if recent else None
    days = None
    if last:
        try:
            days = max(0, (now - datetime.fromisoformat(last["at"])).days)
        except Exception:  # noqa: BLE001
            days = None
    return {"last": last, "days_since_last": days, "recent": recent, "per_branch": per_branch, "scope": scope,
            "contacts_total": await db[CONTACTS_COL].count_documents(cq)}


@router.post("/import/leads")
async def bulk_import_leads(file: UploadFile = File(...), created_by: str = Query(""), created_by_name: str = Query("")):
    """Import leads from Excel/CSV. Columns: Title, Contact Name, Contact Phone, Source, Priority, Product Interest, Estimated Value, Branch, Notes"""
    import openpyxl
    import csv

    content = await file.read()
    now = datetime.now(timezone.utc).isoformat()
    rows = []

    filename = (file.filename or "").lower()
    if filename.endswith(".xlsx") or filename.endswith(".xls"):
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        headers = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i == 0:
                headers = [str(c or "").strip().lower().replace(" ", "_") for c in row]
                continue
            if not any(row):
                continue
            d = {}
            for j, val in enumerate(row):
                if j < len(headers):
                    d[headers[j]] = str(val or "").strip()
            rows.append(d)
        wb.close()
    elif filename.endswith(".csv"):
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            rows.append({k.strip().lower().replace(" ", "_"): v.strip() for k, v in row.items()})
    else:
        raise HTTPException(status_code=400, detail="Unsupported file format. Use .xlsx or .csv")

    created = 0
    skipped = 0
    errors = []
    _import_settings = await get_crm_settings()
    for i, row in enumerate(rows):
        title = row.get("title", "").strip()
        contact_name = (row.get("contact_name") or row.get("name") or "").upper().strip()
        if not title and not contact_name:
            skipped += 1
            continue
        if not title:
            title = f"Lead from {contact_name}"

        try:
            est_val = float(row.get("estimated_value") or row.get("value") or 0)
        except (ValueError, TypeError):
            est_val = 0

        source = row.get("source", "Other")
        if source not in LEAD_SOURCES:
            source = "Other"
        priority = row.get("priority", "warm").lower()
        if priority not in LEAD_PRIORITIES:
            priority = "warm"
        stage = (row.get("stage") or row.get("status") or "mql").strip().lower()
        if stage not in LEAD_STAGES:
            stage = "mql"

        qualification = normalize_qualification(row)
        lead = {
            "lead_id": f"L-{int(datetime.now(timezone.utc).timestamp()*1000)}-{i}",
            "title": title,
            "contact_name": contact_name,
            "contact_phone": row.get("contact_phone") or row.get("phone") or "",
            "whatsapp_number": row.get("whatsapp_number") or row.get("whatsapp") or "",
            "contact_email": row.get("contact_email") or row.get("email") or "",
            "contact_id": None,
            "source": source,
            "stage": stage,
            "priority": priority,
            "branch": (row.get("branch") or "").upper(),
            "assigned_to": created_by,
            "assigned_to_name": created_by_name,
            "estimated_value": est_val,
            "product_interest": row.get("product_interest") or row.get("interest") or "",
            "notes": row.get("notes", ""),
            "tags": [],
            "meta_lead_id": row.get("meta_lead_id") or None,
            "qualification": qualification,
            "design_links": [],
            "attachments": [],
            "store_stage": "",
            "transfer": {"transferred": False},
            "status_history": [_history_entry(None, stage, created_by, created_by_name, "Imported")],
            "next_follow_up": None,
            "won_date": (now if stage == WON_STAGE else None),
            "lost_reason": None,
            "created_by": created_by,
            "created_by_name": created_by_name,
            "created_at": now,
            "updated_at": now,
        }
        lead["lead_score"] = compute_lead_score(lead, _import_settings["score_weights"])
        lead["lead_score_override"] = False
        try:
            await db[LEADS_COL].insert_one(lead)
            created += 1
        except Exception as e:
            errors.append(f"Row {i+2}: {str(e)}")

    return {"created": created, "skipped": skipped, "errors": errors, "total_rows": len(rows)}
