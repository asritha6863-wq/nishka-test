"""pt.308 — IT Asset Management: register (laptops, desktops, mobiles, SIMs, cameras…), hand-over with receipt
confirmation, return / repair / retire, depreciation + warranty, per-type / per-person summaries, Excel import/export,
and the link from Procurement (GRN → asset in stock) to the Helpdesk ticket (collect → confirm → closed)."""
import io
import os
import re
import uuid
import logging
from datetime import datetime, timezone, date, timedelta
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from database import db
from helpers.session_auth import current_actor, actor_rank
from helpers.notifications import create_notification

COO_ROLES = {"coo", "chairman", "md"}

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/assets", tags=["IT Assets"])

ASSET_TYPES = {
    "laptop": {"label": "Laptop", "prefix": "LAP", "life": 3},
    "desktop": {"label": "Desktop", "prefix": "DSK", "life": 4},
    "monitor": {"label": "Monitor", "prefix": "MON", "life": 5},
    "mobile": {"label": "Mobile phone", "prefix": "MOB", "life": 2},
    "sim": {"label": "SIM card", "prefix": "SIM", "life": 0},
    "tablet": {"label": "Tablet", "prefix": "TAB", "life": 3},
    "camera": {"label": "Camera / CCTV", "prefix": "CAM", "life": 4},
    "printer": {"label": "Printer / Scanner", "prefix": "PRN", "life": 5},
    "pos": {"label": "POS terminal", "prefix": "POS", "life": 4},
    "network": {"label": "Network device", "prefix": "NET", "life": 5},
    "license": {"label": "Software licence / subscription", "prefix": "LIC", "life": 1},  # Microsoft 365, antivirus… renewal date = warranty_until
    "furniture": {"label": "Furniture & fixtures", "prefix": "FUR", "life": 7},   # pt.515 — from furniture POs marked as company assets
    "other": {"label": "Other", "prefix": "AST", "life": 3},
}
# pt.309 — depreciation % per year by type (straight-line default; reducing-balance optional). Admin-editable in Settings.
DEFAULT_DEP_RATES = {"laptop": 33.33, "desktop": 25.0, "monitor": 20.0, "mobile": 50.0, "sim": 0.0, "tablet": 33.33, "camera": 25.0, "printer": 20.0, "pos": 25.0, "network": 20.0, "license": 100.0, "furniture": 14.29, "other": 33.33}
DEP_METHODS = ("straight_line", "reducing_balance")
TYPE_ALIASES = {"notebook": "laptop", "macbook": "laptop", "pc": "desktop", "computer": "desktop", "cpu": "desktop", "screen": "monitor", "display": "monitor",
                "phone": "mobile", "smartphone": "mobile", "iphone": "mobile", "ipad": "tablet", "cctv": "camera", "scanner": "printer", "router": "network",
                "switch": "network", "access point": "network", "sim card": "sim", "simcard": "sim", "pos terminal": "pos", "till": "pos",
                "licence": "license", "subscription": "license", "software": "license", "antivirus": "license", "microsoft 365": "license", "office 365": "license"}
STATUSES = {"in_stock": "In stock", "pending_receipt": "Awaiting receipt confirmation", "assigned": "Assigned", "in_repair": "In repair", "retired": "Retired", "lost": "Lost / stolen"}
CONDITIONS = ("new", "good", "fair", "poor")
TAG_RX = re.compile(r"^[A-Z0-9][A-Z0-9\-_/]{1,29}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _r2(x) -> float:
    try:
        return round(float(x or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def _who(u: dict) -> dict:
    return {"employee_id": str(u.get("employee_id") or ""), "name": u.get("name") or u.get("display_name") or str(u.get("employee_id") or "")}


def _hist(actor: dict, action: str, note: str = "") -> dict:
    return {"at": _now(), "by": _who(actor), "action": action, "note": note or ""}


def _caps(u: dict) -> dict:
    role = (u.get("role") or "employee").lower()
    dept = (u.get("department") or "").upper()
    admin = actor_rank(u) >= 1000 or role == "superadmin"
    manage = admin or dept == "IT" or role in COO_ROLES
    view_all = manage or role in ("director", "cluster_director", "zonal_director", "hod", "hr")
    return {"admin": admin, "manage": manage, "view_all": view_all, "branch_view": role == "manager"}


async def _ctx(request: Request):
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    # the session actor carries only id/name/role — department & branch decide asset rights
    full = await db.users.find_one({"employee_id": str(actor.get("employee_id"))}, {"_id": 0, "name": 1, "role": 1, "is_admin": 1, "department": 1, "branch_id": 1}) or {}
    actor = {**full, **{k: v for k, v in actor.items() if v is not None}}
    return actor, _caps(actor)


def _parse_date(v) -> Optional[str]:
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = str(v).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s[:10], fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date '{s}' (use DD/MM/YYYY)")


def _ddmmyyyy(iso: Optional[str]) -> str:
    if not iso:
        return ""
    try:
        return datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return iso


def detect_type(text: str) -> str:
    t = (text or "").lower()
    for k in ASSET_TYPES:
        if k != "other" and re.search(rf"\b{k}s?\b", t):
            return k
    for alias, k in TYPE_ALIASES.items():
        if alias in t:
            return k
    return "other"


def _norm_type(v) -> str:
    s = str(v or "").strip().lower()
    if s in ASSET_TYPES:
        return s
    for k, meta in ASSET_TYPES.items():
        if s == meta["label"].lower() or s == meta["prefix"].lower():
            return k
    return TYPE_ALIASES.get(s) or detect_type(s)


async def get_settings() -> dict:
    s = await db.it_asset_settings.find_one({"key": "main"}, {"_id": 0}) or {}
    rates = {**DEFAULT_DEP_RATES, **{k: float(v) for k, v in (s.get("rates") or {}).items() if k in ASSET_TYPES}}
    return {"method": s.get("method") if s.get("method") in DEP_METHODS else "straight_line", "rates": rates, "digest_ids": [str(x) for x in (s.get("digest_ids") or [])],
            "digest_enabled": s.get("digest_enabled", True), "digest_hour_uae": int(s.get("digest_hour_uae") or 9), "updated_at": s.get("updated_at"), "updated_by": s.get("updated_by"),
            "digest_last_sent": s.get("digest_last_sent")}


def _pdate(a: dict) -> Optional[date]:
    d = (a.get("purchase") or {}).get("date")
    if not d:
        return None
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def value_at(a: dict, on: date, settings: dict) -> Optional[float]:
    """Book value on a date: cost less depreciation at the type's % per year (asset-level override wins), pro-rata by days."""
    d0 = _pdate(a)
    cost = _r2((a.get("purchase") or {}).get("cost"))
    if d0 is None or not cost:
        return cost if cost else 0.0
    if on < d0:
        return None  # not yet owned
    rate = a.get("depreciation_pct")
    rate = float(rate) if rate is not None else settings["rates"].get(a.get("type") or "other", DEFAULT_DEP_RATES["other"])
    years = (on - d0).days / 365.25
    if rate <= 0:
        return cost
    if settings["method"] == "reducing_balance":
        return _r2(cost * (1 - rate / 100.0) ** years)
    return _r2(max(0.0, cost * (1 - rate / 100.0 * years)))


def enrich(a: dict, settings: Optional[dict] = None) -> dict:
    """Age, book value (per Settings depreciation), year-end schedule, warranty / renewal state — computed on read."""
    settings = settings or {"method": "straight_line", "rates": DEFAULT_DEP_RATES}
    a = dict(a)
    meta = ASSET_TYPES.get(a.get("type") or "other", ASSET_TYPES["other"])
    a["type_label"] = meta["label"]
    a["status_label"] = STATUSES.get(a.get("status") or "", a.get("status") or "")
    a["is_license"] = a.get("type") == "license"
    p = a.get("purchase") or {}
    cost = _r2(p.get("cost"))
    today = date.today()
    d0 = _pdate(a)
    a["age_years"] = round((today - d0).days / 365.25, 2) if d0 else None
    rate = a.get("depreciation_pct")
    a["depreciation_rate"] = float(rate) if rate is not None else settings["rates"].get(a.get("type") or "other", DEFAULT_DEP_RATES["other"])
    a["depreciation_method"] = settings["method"]
    dead = a.get("status") in ("retired", "lost")
    a["book_value"] = 0.0 if dead else (value_at(a, today, settings) if d0 else cost)
    sched = []
    if d0 and cost and not dead:
        for y in range(d0.year, today.year + 2):
            v = value_at(a, date(y, 12, 31), settings)
            if v is not None:
                sched.append({"year": y, "value": v, "projected": y >= today.year})
    a["schedule"] = sched
    w = p.get("warranty_until")
    if w:
        try:
            wd = datetime.strptime(w[:10], "%Y-%m-%d").date()
            a["warranty_status"] = "expired" if wd < today else ("expiring" if wd <= today + timedelta(days=60) else "active")
            a["warranty_days_left"] = (wd - today).days
        except ValueError:
            a["warranty_status"] = "none"
    else:
        a["warranty_status"] = "none"
    a["purchase_date_display"] = _ddmmyyyy(p.get("date"))
    ph = a.get("pending_handover") or {}
    if a.get("status") == "pending_receipt" and ph.get("at"):
        try:
            a["pending_hours"] = round((datetime.now(timezone.utc) - datetime.fromisoformat(ph["at"])).total_seconds() / 3600, 1)
        except ValueError:
            a["pending_hours"] = None
    else:
        a["pending_hours"] = None
    return a


async def next_tag(asset_type: str) -> str:
    meta = ASSET_TYPES.get(asset_type, ASSET_TYPES["other"])
    while True:
        doc = await db.it_asset_counters.find_one_and_update({"key": meta["prefix"]}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
        tag = f"NJ-{meta['prefix']}-{int(doc['seq']):04d}"
        if not await db.it_assets.find_one({"tag": tag}, {"_id": 1}):
            return tag


async def _employee(eid: str) -> dict:
    u = await db.users.find_one({"employee_id": str(eid or "").strip()}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1, "branch_id": 1, "is_active": 1})
    if not u:
        raise HTTPException(status_code=404, detail=f"Employee {eid} not found")
    return {"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "department": u.get("department") or "", "branch_id": u.get("branch_id") or ""}


def _scope(actor: dict, caps: dict) -> dict:
    if caps["view_all"]:
        return {}
    if caps["branch_view"]:
        return {"$or": [{"branch": str(actor.get("branch_id") or "").upper()}, {"assigned_to.employee_id": str(actor.get("employee_id"))}, {"pending_handover.to.employee_id": str(actor.get("employee_id"))}]}
    return {"$or": [{"assigned_to.employee_id": str(actor.get("employee_id"))}, {"pending_handover.to.employee_id": str(actor.get("employee_id"))}]}


async def _get(asset_id: str, actor: dict, caps: dict) -> dict:
    a = await db.it_assets.find_one({"asset_id": asset_id}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Asset not found")
    eid = str(actor.get("employee_id"))
    mine = (a.get("assigned_to") or {}).get("employee_id") == eid or ((a.get("pending_handover") or {}).get("to") or {}).get("employee_id") == eid
    if not (caps["view_all"] or mine or (caps["branch_view"] and a.get("branch") == str(actor.get("branch_id") or "").upper())):
        # the ticket's creator may see the asset bought for their request
        if not (a.get("ticket_id") and await db.tickets.find_one({"ticket_id": a["ticket_id"], "created_by": eid}, {"_id": 1})):
            raise HTTPException(status_code=403, detail="You can only see assets assigned to you")
    return a


def _manage_only(caps: dict):
    if not caps["manage"]:
        raise HTTPException(status_code=403, detail="Only the IT team or an admin can manage assets")


# ─────────────────────────────── models ───────────────────────────────
class PurchaseIn(BaseModel):
    date: Optional[str] = None
    cost: Optional[float] = 0
    supplier: Optional[str] = ""
    invoice_no: Optional[str] = ""
    po_number: Optional[str] = ""
    pr_number: Optional[str] = ""
    warranty_until: Optional[str] = None


class AssetIn(BaseModel):
    tag: Optional[str] = ""
    type: str = "other"
    brand: Optional[str] = ""
    model: Optional[str] = ""
    serial: Optional[str] = ""
    imei: Optional[str] = ""
    sim_number: Optional[str] = ""
    phone_number: Optional[str] = ""
    specs: Optional[str] = ""
    condition: Optional[str] = "good"
    branch: Optional[str] = ""
    location: Optional[str] = ""
    purchase: Optional[PurchaseIn] = None
    useful_life_years: Optional[float] = None
    depreciation_pct: Optional[float] = None  # pt.309 — per-asset override of the type's % per year
    seats: Optional[int] = None  # licences / subscriptions
    notes: Optional[str] = ""
    assigned_to: Optional[str] = None  # employee_id — legacy / already-in-use asset (no confirmation round-trip)


class NoteIn(BaseModel):
    note: Optional[str] = ""
    condition: Optional[str] = None


class AssignIn(BaseModel):
    to_employee_id: str  # not `employee_id` — the session guard treats that as an identity claim
    note: Optional[str] = ""


def _clean_purchase(p: Optional[PurchaseIn]) -> dict:
    p = p or PurchaseIn()
    try:
        d = _parse_date(p.date) if p.date else None
        w = _parse_date(p.warranty_until) if p.warranty_until else None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"date": d, "cost": _r2(p.cost), "supplier": (p.supplier or "").strip(), "invoice_no": (p.invoice_no or "").strip(),
            "po_number": (p.po_number or "").strip(), "pr_number": (p.pr_number or "").strip(), "warranty_until": w}


async def _validate_tag(tag: str, exclude_id: Optional[str] = None) -> str:
    t = (tag or "").strip().upper()
    if not TAG_RX.match(t):
        raise HTTPException(status_code=400, detail="Asset tag: 2–30 characters, letters / digits / - _ /")
    q = {"tag": t}
    if exclude_id:
        q["asset_id"] = {"$ne": exclude_id}
    if await db.it_assets.find_one(q, {"_id": 1}):
        raise HTTPException(status_code=409, detail=f"Asset tag {t} already exists")
    return t


# ─────────────────────────────── read ───────────────────────────────
@router.get("/me")
async def me(request: Request):
    actor, caps = await _ctx(request)
    branches = await db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "name": 1}).sort("name", 1).to_list(100)
    return {"caps": caps, "types": [{"key": k, **v} for k, v in ASSET_TYPES.items()], "statuses": [{"key": k, "label": v} for k, v in STATUSES.items()],
            "conditions": list(CONDITIONS), "branches": [b["name"] for b in branches]}


@router.get("/people")
async def people(request: Request, q: str = ""):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    filt = {"is_active": {"$ne": False}}
    if q.strip():
        filt["$or"] = [{"name": {"$regex": re.escape(q.strip()), "$options": "i"}}, {"employee_id": {"$regex": f"^{re.escape(q.strip())}"}}]
    rows = await db.users.find(filt, {"_id": 0, "employee_id": 1, "name": 1, "department": 1, "branch_id": 1}).sort("name", 1).to_list(40)
    return {"people": rows}


@router.get("")
async def list_assets(request: Request, type: Optional[str] = None, status: Optional[str] = None, branch: Optional[str] = None,
                      holder: Optional[str] = None, q: Optional[str] = None, sort: str = "tag", limit: int = 500):
    actor, caps = await _ctx(request)
    try:
        from routes.ticket_spares import sweep_reservations  # pt.339 — stale "reserved for TKT-…" badges drop off on read
        await sweep_reservations()
    except Exception as _se:  # noqa: BLE001
        logger.warning("[assets] reservation sweep failed: %s", _se)
    filt = _scope(actor, caps)
    if type:
        filt["type"] = type
    if status:
        filt["status"] = status
    if branch:
        filt["branch"] = branch.upper()
    if holder:  # `employee_id` would be read as an identity claim by the session guard
        filt["assigned_to.employee_id"] = holder
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        filt["$and"] = [{"$or": [{"tag": rx}, {"brand": rx}, {"model": rx}, {"serial": rx}, {"imei": rx}, {"sim_number": rx}, {"phone_number": rx}, {"assigned_to.name": rx}, {"notes": rx}]}]
    order = {"tag": [("tag", 1)], "newest": [("created_at", -1)], "cost": [("purchase.cost", -1)], "person": [("assigned_to.name", 1), ("tag", 1)], "type": [("type", 1), ("tag", 1)]}.get(sort, [("tag", 1)])
    rows = await db.it_assets.find(filt, {"_id": 0, "history": 0}).sort(order).to_list(max(1, min(limit, 2000)))
    st = await get_settings()
    return {"assets": [enrich(a, st) for a in rows], "count": len(rows)}


@router.get("/summary")
async def summary(request: Request):
    actor, caps = await _ctx(request)
    st = await get_settings()
    rows = [enrich(a, st) for a in await db.it_assets.find(_scope(actor, caps), {"_id": 0, "history": 0}).to_list(5000)]
    live = [a for a in rows if a["status"] not in ("retired", "lost")]
    # pt.309 — valuation by year-end (whole register, per Settings depreciation) + today
    today = date.today()
    years = sorted({_pdate(a).year for a in live if _pdate(a)} | {today.year})
    valuation = []
    for y in range(min(years), today.year + 2):
        vals = [value_at(a, date(y, 12, 31), st) for a in live]
        valuation.append({"year": y, "value": _r2(sum(v for v in vals if v)), "assets": sum(1 for v in vals if v is not None), "projected": y >= today.year})
    by_type = {}
    for a in rows:
        t = by_type.setdefault(a["type"], {"type": a["type"], "label": a["type_label"], "count": 0, "in_stock": 0, "assigned": 0, "pending_receipt": 0, "in_repair": 0, "retired": 0, "cost": 0.0, "book_value": 0.0})
        t["count"] += 1
        key = a["status"] if a["status"] in ("in_stock", "assigned", "pending_receipt", "in_repair") else "retired"
        t[key] += 1
        if a["status"] not in ("retired", "lost"):
            t["cost"] = _r2(t["cost"] + _r2((a.get("purchase") or {}).get("cost")))
            t["book_value"] = _r2(t["book_value"] + a["book_value"])
    by_status = {}
    for a in rows:
        by_status[a["status"]] = by_status.get(a["status"], 0) + 1
    by_branch = {}
    for a in live:
        by_branch[a.get("branch") or "—"] = by_branch.get(a.get("branch") or "—", 0) + 1
    people = {}
    for a in live:
        who = a.get("assigned_to") or (a.get("pending_handover") or {}).get("to")
        if not who:
            continue
        p = people.setdefault(who["employee_id"], {"employee_id": who["employee_id"], "name": who.get("name") or who["employee_id"], "department": who.get("department") or "", "count": 0, "cost": 0.0, "book_value": 0.0, "by_type": {}, "pending": 0})
        p["count"] += 1
        p["cost"] = _r2(p["cost"] + _r2((a.get("purchase") or {}).get("cost")))
        p["book_value"] = _r2(p["book_value"] + a["book_value"])
        p["by_type"][a["type_label"]] = p["by_type"].get(a["type_label"], 0) + 1
        if a["status"] == "pending_receipt":
            p["pending"] += 1
    return {
        "total": len(live), "retired": len(rows) - len(live), "in_stock": by_status.get("in_stock", 0), "assigned": by_status.get("assigned", 0),
        "pending_receipt": by_status.get("pending_receipt", 0), "in_repair": by_status.get("in_repair", 0),
        "total_cost": _r2(sum(_r2((a.get("purchase") or {}).get("cost")) for a in live)), "total_book_value": _r2(sum(a["book_value"] for a in live)),
        "warranty_expiring": sum(1 for a in live if a["warranty_status"] == "expiring"), "warranty_expired": sum(1 for a in live if a["warranty_status"] == "expired"),
        "by_type": sorted(by_type.values(), key=lambda x: -x["count"]), "by_status": [{"status": k, "label": STATUSES.get(k, k), "count": v} for k, v in by_status.items()],
        "by_branch": sorted([{"branch": k, "count": v} for k, v in by_branch.items()], key=lambda x: -x["count"]),
        "by_person": sorted(people.values(), key=lambda x: (-x["count"], x["name"])),
        "valuation": valuation, "depreciation": {"method": st["method"], "rates": st["rates"]},
        "renewals_due": sum(1 for a in live if a["is_license"] and a["warranty_status"] in ("expiring", "expired")),
    }


@router.get("/my")
async def my_assets(request: Request):
    actor, caps = await _ctx(request)
    eid = str(actor.get("employee_id"))
    rows = await db.it_assets.find({"$or": [{"assigned_to.employee_id": eid}, {"pending_handover.to.employee_id": eid}], "status": {"$nin": ["retired", "lost"]}}, {"_id": 0, "history": 0}).sort("type", 1).to_list(200)
    st = await get_settings()
    rows = [enrich(a, st) for a in rows]
    return {"assets": rows, "pending": [a for a in rows if a["status"] == "pending_receipt"], "count": len([a for a in rows if a["status"] == "assigned"])}


@router.get("/for-ticket/{ticket_id}")
async def assets_for_ticket(ticket_id: str, request: Request):
    """Assets bought for a Helpdesk ticket — visible to IT, admins, the ticket's creator and the person it is FOR."""
    actor, caps = await _ctx(request)
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "created_by": 1, "created_by_name": 1, "assigned_to": 1, "for_employee": 1})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    eid = str(actor.get("employee_id"))
    if not (caps["manage"] or t.get("created_by") == eid or t.get("assigned_to") == eid or str((t.get("for_employee") or {}).get("employee_id") or "") == eid):
        raise HTTPException(status_code=403, detail="Not your ticket")
    rows = await db.it_assets.find({"ticket_id": ticket_id}, {"_id": 0, "history": 0}).sort("tag", 1).to_list(50)
    st = await get_settings()
    return {"assets": [enrich(a, st) for a in rows], "creator": {"employee_id": t.get("created_by"), "name": t.get("created_by_name")}}


@router.get("/export.xlsx")
async def export_xlsx(request: Request):
    actor, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only IT / management can export the register")
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    st = await get_settings()
    rows = [enrich(a, st) for a in await db.it_assets.find({}, {"_id": 0, "history": 0}).sort([("type", 1), ("tag", 1)]).to_list(5000)]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Assets"
    heads = ["Asset Tag", "Type", "Brand", "Model", "Serial No", "IMEI", "SIM Number", "Phone Number", "Branch", "Location", "Status", "Condition", "Assigned To (ID)", "Assigned To (Name)", "Department",
             "Purchase Date", "Cost (AED)", "Depreciation %/yr", "Book Value (AED)", "Age (years)", "Seats", "Supplier", "Invoice No", "PO Number", "PR Number", "Warranty / Renewal Until", "Warranty", "Notes"]
    ws.append(heads)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0F766E")
    for a in rows:
        p = a.get("purchase") or {}
        who = a.get("assigned_to") or {}
        ws.append([a.get("tag"), a["type_label"], a.get("brand"), a.get("model"), a.get("serial"), a.get("imei"), a.get("sim_number"), a.get("phone_number"), a.get("branch"), a.get("location"), a["status_label"], a.get("condition"),
                   who.get("employee_id"), who.get("name"), who.get("department"), _ddmmyyyy(p.get("date")), p.get("cost"), a["depreciation_rate"], a["book_value"], a.get("age_years"), a.get("seats"), p.get("supplier"), p.get("invoice_no"), p.get("po_number"), p.get("pr_number"),
                   _ddmmyyyy(p.get("warranty_until")), a["warranty_status"], a.get("notes")])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(40, max(12, max(len(str(c.value or "")) for c in col) + 2))
    s = await summary(request)
    ws2 = wb.create_sheet("Summary")
    ws2.append(["Type", "Total", "In stock", "Assigned", "Awaiting receipt", "In repair", "Retired / lost", "Cost (AED)", "Book value (AED)"])
    for t in s["by_type"]:
        ws2.append([t["label"], t["count"], t["in_stock"], t["assigned"], t["pending_receipt"], t["in_repair"], t["retired"], t["cost"], t["book_value"]])
    ws2.append([])
    ws2.append(["Total live assets", s["total"], "", "", "", "", "", s["total_cost"], s["total_book_value"]])
    ws2.append([])
    ws2.append(["Valuation by year-end", "Value (AED)", "Assets", "Method", st["method"]])
    for v in s["valuation"]:
        ws2.append([f"31/12/{v['year']}" + (" (projected)" if v["projected"] else ""), v["value"], v["assets"]])
    ws3 = wb.create_sheet("By person")
    ws3.append(["Employee ID", "Name", "Department", "Assets", "Breakdown", "Cost (AED)", "Book value (AED)"])
    for p in s["by_person"]:
        ws3.append([p["employee_id"], p["name"], p["department"], p["count"], ", ".join(f"{v} {k}" for k, v in p["by_type"].items()), p["cost"], p["book_value"]])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fn = f"Nishka_IT_Assets_{datetime.now().strftime('%d-%m-%Y')}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{fn}"'})


IMPORT_COLS = ["Asset Tag", "Type", "Brand", "Model", "Serial No", "IMEI", "SIM Number", "Phone Number", "Branch", "Location", "Condition", "Assigned To (Employee ID)",
               "Purchase Date (DD/MM/YYYY)", "Cost (AED)", "Supplier", "Invoice No", "Warranty / Renewal Until (DD/MM/YYYY)", "Seats", "Depreciation % per year (optional)", "Notes"]


@router.get("/import-template.xlsx")
async def import_template(request: Request):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Assets"
    ws.append(IMPORT_COLS)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0F766E")
    samples = [
        ["", "Laptop", "Dell", "Latitude 5440", "ABC123", "", "", "", "HO", "Accounts", "good", "081", "15/03/2024", 3500, "Jumbo Electronics", "INV-1001", "15/03/2027", "", "", "Leave Asset Tag blank to auto-number"],
        ["IT-023", "Desktop", "HP", "ProDesk 400 G7", "5CD1234", "", "", "", "HO", "Finance", "good", "107", "10/01/2023", 2400, "Sharaf DG", "INV-0877", "10/01/2026", "", "", "Existing sticker tag kept as-is"],
        ["", "Mobile", "Samsung", "Galaxy A54", "", "356789012345678", "", "", "HO", "", "good", "019", "05/06/2024", 1300, "du", "", "05/06/2026", "", "", ""],
        ["NJ-SIM-0001", "SIM", "du", "Business 5G", "", "", "8997100000000000001", "0501234567", "HO", "", "good", "107", "01/01/2024", 0, "du", "", "", "", "", "SIM: brand = telco, model = plan"],
        ["", "Camera", "Hikvision", "DS-2CD2143", "HK998877", "", "", "", "DEIRA", "Showroom", "good", "", "20/08/2023", 650, "", "", "20/08/2025", "", "", "No employee = company asset at the branch"],
        ["", "Licence", "Microsoft", "Microsoft 365 Business Standard", "", "", "", "", "HO", "", "good", "", "01/11/2025", 5400, "Microsoft", "", "01/11/2026", 12, 100, "Licence / subscription: 'Warranty / Renewal Until' = renewal date; Seats = users"],
        ["", "Licence", "Kaspersky", "Endpoint Security Cloud", "", "", "", "", "HO", "", "good", "", "15/02/2026", 1800, "Kaspersky", "", "15/02/2027", 25, 100, "Antivirus renewal shows in the Monday digest"],
    ]
    for r in samples:
        ws.append(r)
    for i, w in enumerate([14, 12, 14, 30, 16, 18, 22, 14, 10, 14, 10, 14, 20, 11, 20, 12, 30, 8, 14, 50], start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    ws2 = wb.create_sheet("How to fill")
    for line in ["One row per asset. Delete the sample rows before importing (or keep the ones you want).",
                 "Asset Tag: blank → auto (NJ-LAP-0001…); or type the sticker tag already on the device.",
                 "Type: " + ", ".join(v["label"] for v in ASSET_TYPES.values()) + " (aliases like PC, Notebook, Phone, Antivirus also work).",
                 "Assigned To: the employee ID (e.g. 081) if someone already uses it — it is registered to them directly. Leave blank for stock / company assets.",
                 "Purchase Date / Cost: older dates are fine — book value is computed from Settings → depreciation % per year.",
                 "Warranty / Renewal Until: hardware warranty end, or the renewal date for licences & subscriptions (Microsoft 365, antivirus…).",
                 "Seats: licences only. Depreciation % per year: optional per-asset override.", "Dates: DD/MM/YYYY."]:
        ws2.append([line])
    ws2.column_dimensions["A"].width = 120
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": 'attachment; filename="Nishka_Assets_Import_Template.xlsx"'})


def _col(h: str) -> str:
    return re.sub(r"[^a-z]", "", (h or "").lower().split("(")[0])


@router.post("/import")
async def import_xlsx(request: Request, file: UploadFile = File(...), dry_run: bool = True, mode: str = "skip"):
    """Bulk-load the existing register. Rows with an Assigned-To are marked assigned immediately (already in use — no
    confirmation round-trip). dry_run=true previews and validates without writing. mode=update → a row whose Asset Tag
    already exists overwrites that asset's details (re-import corrections) instead of being rejected."""
    actor, caps = await _ctx(request)
    _manage_only(caps)
    update_mode = mode == "update"
    import openpyxl
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="Please upload an .xlsx file (use the template)")
    ws = wb["Assets"] if "Assets" in wb.sheetnames else wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=400, detail="The sheet is empty")
    heads = [_col(str(h or "")) for h in rows[0]]
    want = {"assettag": "tag", "type": "type", "brand": "brand", "model": "model", "serialno": "serial", "serial": "serial", "imei": "imei", "simnumber": "sim_number", "phonenumber": "phone_number", "branch": "branch",
            "location": "location", "condition": "condition", "assignedto": "assigned_to", "assignedtoemployeeid": "assigned_to", "employeeid": "assigned_to", "purchasedate": "purchase_date", "cost": "cost", "costaed": "cost",
            "supplier": "supplier", "invoiceno": "invoice_no", "warrantyuntil": "warranty_until", "warrantyrenewaluntil": "warranty_until", "renewaluntil": "warranty_until", "renewaldate": "warranty_until",
            "notes": "notes", "status": "status", "seats": "seats", "depreciationperyear": "depreciation_pct", "depreciation": "depreciation_pct", "depreciationyr": "depreciation_pct"}
    idx = {want[h]: i for i, h in enumerate(heads) if h in want}
    if "type" not in idx:
        raise HTTPException(status_code=400, detail="The header row needs at least a 'Type' column (download the template)")
    branches = {b["name"].upper() for b in await db.branches.find({}, {"_id": 0, "name": 1}).to_list(200)}
    seen_tags, seen_serials, out, ok_docs = set(), set(), [], []

    def cell(r, k):
        i = idx.get(k)
        v = r[i] if i is not None and i < len(r) else None
        return "" if v is None else (v if isinstance(v, (datetime, date)) else str(v).strip())

    for n, r in enumerate(rows[1:], start=2):
        if not any(v not in (None, "") for v in r):
            continue
        errs = []
        existing = None
        t = _norm_type(cell(r, "type"))
        if not cell(r, "type"):
            errs.append("Type missing")
        tag = str(cell(r, "tag") or "").upper()
        if tag:
            if not TAG_RX.match(tag):
                errs.append(f"Bad tag '{tag}'")
            elif tag in seen_tags:
                errs.append(f"Tag {tag} repeated in the sheet")
            else:
                existing = await db.it_assets.find_one({"tag": tag}, {"_id": 0, "history": 0})
                if existing and not update_mode:
                    errs.append(f"Tag {tag} already exists")
            seen_tags.add(tag)
        serial = str(cell(r, "serial") or "")
        if serial:
            dup_q = {"serial": {"$regex": f"^{re.escape(serial)}$", "$options": "i"}}
            if existing:
                dup_q["asset_id"] = {"$ne": existing["asset_id"]}
            if serial.upper() in seen_serials or await db.it_assets.find_one(dup_q, {"_id": 1}):
                errs.append(f"Serial {serial} already exists")
            seen_serials.add(serial.upper())
        branch = str(cell(r, "branch") or "").upper()
        if branch and branches and branch not in branches:
            errs.append(f"Unknown branch '{branch}'")
        who = None
        a_raw = str(cell(r, "assigned_to") or "")
        if a_raw:
            eid = a_raw.split(".")[0]
            eid = eid.zfill(3) if eid.isdigit() and len(eid) < 3 else eid
            u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1, "branch_id": 1})
            if not u:
                errs.append(f"Employee '{a_raw}' not found")
            else:
                who = {"employee_id": u["employee_id"], "name": u.get("name") or eid, "department": u.get("department") or "", "branch_id": u.get("branch_id") or ""}
                branch = branch or str(u.get("branch_id") or "").upper()
        try:
            pdate = _parse_date(cell(r, "purchase_date"))
            wdate = _parse_date(cell(r, "warranty_until"))
        except ValueError as e:
            errs.append(str(e))
            pdate = wdate = None
        cond = str(cell(r, "condition") or "good").lower()
        if cond not in CONDITIONS:
            cond = "good"
        st_raw = str(cell(r, "status") or "").lower().replace(" ", "_")
        status = "assigned" if who else (st_raw if st_raw in ("in_stock", "in_repair", "retired", "lost") else "in_stock")
        seats_raw, dep_raw = cell(r, "seats"), cell(r, "depreciation_pct")
        try:
            seats = int(float(seats_raw)) if seats_raw not in ("", None) else None
            dep = float(dep_raw) if dep_raw not in ("", None) else None
            if dep is not None and not (0 <= dep <= 100):
                errs.append("Depreciation % must be 0–100")
        except (TypeError, ValueError):
            errs.append("Seats / Depreciation must be numbers")
            seats = dep = None
        doc = {"tag": tag, "type": t, "brand": str(cell(r, "brand") or ""), "model": str(cell(r, "model") or ""), "serial": serial, "imei": str(cell(r, "imei") or "").split(".")[0], "sim_number": str(cell(r, "sim_number") or "").split(".")[0],
               "phone_number": str(cell(r, "phone_number") or "").split(".")[0], "branch": branch, "location": str(cell(r, "location") or ""), "condition": cond, "status": status, "assigned_to": who,
               "purchase": {"date": pdate, "cost": _r2(cell(r, "cost")), "supplier": str(cell(r, "supplier") or ""), "invoice_no": str(cell(r, "invoice_no") or ""), "po_number": "", "pr_number": "", "warranty_until": wdate},
               "seats": seats, "depreciation_pct": dep, "notes": str(cell(r, "notes") or "")}
        if existing:
            doc["_update_of"] = existing
        out.append({"row": n, "tag": tag or "(auto)", "type": ASSET_TYPES[t]["label"], "brand_model": f"{doc['brand']} {doc['model']}".strip(), "serial": serial, "assigned_to": (who or {}).get("name") or "", "cost": doc["purchase"]["cost"], "errors": errs,
                    "action": "update" if existing else "insert"})
        if not errs:
            ok_docs.append(doc)
    updates = [d for d in ok_docs if d.get("_update_of")]
    inserts = [d for d in ok_docs if not d.get("_update_of")]
    result = {"rows": out, "valid": len(ok_docs), "invalid": sum(1 for o in out if o["errors"]), "dry_run": dry_run, "inserted": 0, "updated": 0, "to_insert": len(inserts), "to_update": len(updates), "mode": "update" if update_mode else "skip"}
    if dry_run or not ok_docs:
        return result
    ts = _now()
    for d in updates:
        old = d.pop("_update_of")
        upd = {k: d[k] for k in ("type", "brand", "model", "serial", "imei", "sim_number", "phone_number", "branch", "location", "condition", "purchase", "seats", "depreciation_pct", "notes")}
        if d["assigned_to"] and (old.get("assigned_to") or {}).get("employee_id") != d["assigned_to"]["employee_id"]:
            upd.update({"assigned_to": d["assigned_to"], "status": "assigned", "pending_handover": None, "assigned_at": ts, "acknowledged_at": ts})
        # keep PO / PR / GRN references that the sheet does not carry
        upd["purchase"] = {**(old.get("purchase") or {}), **{k: v for k, v in d["purchase"].items() if k not in ("po_number", "pr_number")}}
        changed = [k for k in upd if upd[k] != old.get(k)]
        upd["updated_at"] = ts
        await db.it_assets.update_one({"asset_id": old["asset_id"]}, {"$set": upd, "$push": {"history": _hist(actor, "imported", f"Updated from {file.filename}: " + (", ".join(changed) or "no changes"))}})
    for d in inserts:
        d["tag"] = d["tag"] or await next_tag(d["type"])
        d.update({"asset_id": str(uuid.uuid4()), "specs": "", "useful_life_years": None, "pending_handover": None, "ticket_id": None, "pr_id": None,
                  "assigned_at": ts if d["assigned_to"] else None, "acknowledged_at": ts if d["assigned_to"] else None, "created_at": ts, "updated_at": ts, "created_by": _who(actor),
                  "history": [_hist(actor, "imported", f"Bulk import from {file.filename}" + (f" — already in use by {d['assigned_to']['name']}" if d["assigned_to"] else ""))]})
    if inserts:
        await db.it_assets.insert_many(inserts)
    result["inserted"] = len(inserts)
    result["updated"] = len(updates)
    return result


# ─────────────────────────────── pt.309 — settings (depreciation / digest) ───────────────────────────────
class SettingsIn(BaseModel):
    method: Optional[str] = None
    rates: Optional[dict] = None
    digest_ids: Optional[List[str]] = None
    digest_enabled: Optional[bool] = None
    digest_hour_uae: Optional[int] = None


@router.get("/settings")
async def read_settings(request: Request):
    actor, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only IT / management can see asset settings")
    s = await get_settings()
    s["types"] = [{"key": k, "label": v["label"], "default_rate": DEFAULT_DEP_RATES[k]} for k, v in ASSET_TYPES.items()]
    s["can_edit"] = caps["manage"]
    return s


@router.put("/settings")
async def write_settings(body: SettingsIn, request: Request):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    upd = {"updated_at": _now(), "updated_by": _who(actor)}
    if body.method is not None:
        if body.method not in DEP_METHODS:
            raise HTTPException(status_code=400, detail="method must be straight_line or reducing_balance")
        upd["method"] = body.method
    if body.rates is not None:
        clean = {}
        for k, v in body.rates.items():
            if k not in ASSET_TYPES:
                continue
            try:
                f = float(v)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"Depreciation for {ASSET_TYPES[k]['label']} must be a number")
            if not 0 <= f <= 100:
                raise HTTPException(status_code=400, detail=f"Depreciation for {ASSET_TYPES[k]['label']} must be between 0 and 100 %")
            clean[k] = round(f, 2)
        upd["rates"] = {**((await db.it_asset_settings.find_one({"key": "main"}, {"_id": 0, "rates": 1}) or {}).get("rates") or {}), **clean}
    if body.digest_ids is not None:
        upd["digest_ids"] = [str(x).strip() for x in body.digest_ids if str(x).strip()]
    if body.digest_enabled is not None:
        upd["digest_enabled"] = bool(body.digest_enabled)
    if body.digest_hour_uae is not None:
        if not 6 <= int(body.digest_hour_uae) <= 20:
            raise HTTPException(status_code=400, detail="Digest hour must be between 06 and 20 (UAE)")
        upd["digest_hour_uae"] = int(body.digest_hour_uae)
    await db.it_asset_settings.update_one({"key": "main"}, {"$set": upd}, upsert=True)
    return await read_settings(request)


# ─────────────────────────────── pt.309 — QR labels ───────────────────────────────
def _asset_url(base: str, asset_id: str) -> str:
    return f"{(base or '').rstrip('/')}/it-assets/{asset_id}"


def _qr_png(data: str, box: int = 6) -> bytes:
    import qrcode
    img = qrcode.make(data, box_size=box, border=1)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _label_base(request: Request, base: Optional[str]) -> str:
    if base:
        return base
    ref = request.headers.get("origin") or request.headers.get("referer") or ""
    if ref:
        from urllib.parse import urlsplit
        u = urlsplit(ref)
        return f"{u.scheme}://{u.netloc}"
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


@router.get("/{asset_id}/qr.png")
async def asset_qr(asset_id: str, request: Request, base: Optional[str] = None):
    actor, caps = await _ctx(request)
    await _get(asset_id, actor, caps)
    from fastapi.responses import Response
    return Response(content=_qr_png(_asset_url(_label_base(request, base), asset_id), box=8), media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


def _draw_label(c, x, y, w, h, a: dict, url: str):
    """One sticker: QR on the left, tag / type / model / serial on the right, brand line at the bottom."""
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    pad = 1.6 * mm
    q = min(h - 2 * pad, 24 * mm)
    c.drawImage(ImageReader(io.BytesIO(_qr_png(url, box=4))), x + pad, y + (h - q) / 2, q, q, mask="auto")
    tx = x + pad + q + 1.5 * mm
    tw = w - (tx - x) - pad
    c.setFont("Helvetica-Bold", 11 if w > 55 * mm else 9.5)
    c.drawString(tx, y + h - pad - 3.6 * mm, (a.get("tag") or "")[:18])
    c.setFont("Helvetica", 7)
    line2 = " · ".join(s for s in [ASSET_TYPES.get(a.get("type") or "other", ASSET_TYPES["other"])["label"], a.get("brand") or ""] if s)[:40]
    c.drawString(tx, y + h - pad - 7.4 * mm, line2)
    c.drawString(tx, y + h - pad - 10.6 * mm, (a.get("model") or "")[:40])
    c.setFont("Helvetica", 6)
    ser = a.get("serial") or a.get("imei") or a.get("sim_number") or ""
    if ser:
        c.drawString(tx, y + h - pad - 13.6 * mm, f"SN {ser}"[:38])
    c.setFont("Helvetica-Oblique", 6)
    c.setFillColorRGB(0.06, 0.46, 0.43)
    c.drawString(tx, y + pad + 0.6 * mm, "Nishka Jewellery · IT Assets")
    c.setFillColorRGB(0, 0, 0)
    c.setStrokeColorRGB(0.85, 0.85, 0.85)
    c.setLineWidth(0.3)
    c.roundRect(x + 0.4 * mm, y + 0.4 * mm, w - 0.8 * mm, h - 0.8 * mm, 1.5 * mm, stroke=1, fill=0)
    _ = tw


@router.get("/labels.pdf")
async def labels_pdf(request: Request, ids: Optional[str] = None, layout: str = "a4", base: Optional[str] = None, type: Optional[str] = None,
                     status: Optional[str] = None, branch: Optional[str] = None, holder: Optional[str] = None, q: Optional[str] = None):
    """QR sticker sheet. layout=a4 → 24 labels (3×8, 63.5×33.9 mm, Avery L7159/J8159); layout=roll → one 62×29 mm label per page (label printers)."""
    actor, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only IT / management can print labels")
    if ids:
        rows = await db.it_assets.find({"asset_id": {"$in": [i for i in ids.split(",") if i]}}, {"_id": 0, "history": 0}).sort("tag", 1).to_list(500)
    else:
        lst = await list_assets(request, type=type, status=status, branch=branch, holder=holder, q=q, sort="tag", limit=500)
        rows = lst["assets"]
    if not rows:
        raise HTTPException(status_code=404, detail="No assets to print")
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    url_base = _label_base(request, base)
    buf = io.BytesIO()
    if layout == "roll":
        W, H = 62 * mm, 29 * mm
        c = canvas.Canvas(buf, pagesize=(W, H))
        for a in rows:
            _draw_label(c, 0, 0, W, H, a, _asset_url(url_base, a["asset_id"]))
            c.showPage()
    else:
        c = canvas.Canvas(buf, pagesize=A4)
        lw, lh, cols, rws = 63.5 * mm, 33.9 * mm, 3, 8
        gx, left, top = 2.5 * mm, 7.25 * mm, 12.9 * mm
        for i, a in enumerate(rows):
            k = i % (cols * rws)
            if i and k == 0:
                c.showPage()
            col, row = k % cols, k // cols
            x = left + col * (lw + gx)
            y = A4[1] - top - (row + 1) * lh
            _draw_label(c, x, y, lw, lh, a, _asset_url(url_base, a["asset_id"]))
        c.showPage()
    c.save()
    buf.seek(0)
    fn = f"Nishka_Asset_Labels_{'roll' if layout == 'roll' else 'A4'}_{datetime.now().strftime('%d-%m-%Y')}.pdf"
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{fn}"'})


# ─────────────────────────────── pt.309 — Monday warranty & renewal digest ───────────────────────────────
DIGEST_LOG = "it_asset_digest_log"


async def digest_rows(settings: Optional[dict] = None, horizon_days: int = 60) -> dict:
    st = settings or await get_settings()
    rows = [enrich(a, st) for a in await db.it_assets.find({"status": {"$nin": ["retired", "lost"]}, "purchase.warranty_until": {"$ne": None}}, {"_id": 0, "history": 0}).to_list(5000)]
    due = [a for a in rows if a["warranty_status"] in ("expiring", "expired") and (a.get("warranty_days_left") or 0) >= -365]
    due.sort(key=lambda a: a.get("warranty_days_left") or 0)
    return {"warranties": [a for a in due if not a["is_license"]], "renewals": [a for a in due if a["is_license"]], "horizon_days": horizon_days}


def _digest_text(data: dict, first: str) -> tuple:
    def line(a):
        d = a.get("warranty_days_left") or 0
        when = f"overdue {-d}d" if d < 0 else ("today" if d == 0 else f"in {d}d")
        who = (a.get("assigned_to") or {}).get("name")
        return f"{a['tag']} {a.get('brand') or ''} {a.get('model') or ''}".strip() + f" — {_ddmmyyyy((a.get('purchase') or {}).get('warranty_until'))} ({when})" + (f" · {who}" if who else "") + (f" · {a.get('seats')} seats" if a.get("seats") else "")
    w, r = data["warranties"], data["renewals"]
    head = f"🛡️ Monday IT digest · {len(w)} warrant{'y' if len(w) == 1 else 'ies'} · {len(r)} renewal{'' if len(r) == 1 else 's'}"
    if not w and not r:
        lead = f"Good morning {first} — no hardware warranty or licence renewal falls due in the next 60 days. Nothing to action."
        return f"{head} | {lead}", f"[Nishka One] {head}", lead, []
    lead = f"Good morning {first} — hardware warranties ending within 60 days (or already expired) and licence / subscription renewals due. Open IT Assets to act."
    parts, table = [], []
    if w:
        parts.append("WARRANTIES: " + " | ".join(line(a) for a in w[:15]))
        table += [(f"Warranty · {a['type_label']}", line(a)) for a in w[:30]]
    if r:
        parts.append("RENEWALS (Microsoft / antivirus / subscriptions): " + " | ".join(line(a) for a in r[:15]))
        table += [("Renewal · licence", line(a)) for a in r[:30]]
    return f"{head} | {lead} | " + " | ".join(parts), f"[Nishka One] {head}", lead, table


async def run_asset_digest(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Monday 09:00 UAE (Settings) once per ISO week → IT department (or Settings digest_ids): in-app + WhatsApp + e-mail."""
    from routes.procurement_alerts import _contacts, _dispatch, _html, app_url, UAE
    st = await get_settings()
    now_uae = datetime.now(timezone.utc) + UAE
    week = f"{now_uae.isocalendar()[0]}-W{now_uae.isocalendar()[1]:02d}"
    if not force:
        if not st.get("digest_enabled", True):
            return {"skipped": True, "reason": "disabled"}
        if now_uae.weekday() != 0 or now_uae.hour < int(st.get("digest_hour_uae") or 9):
            return {"skipped": True, "reason": "not Monday digest hour"}
        if (st.get("digest_last_sent") or {}).get("week") == week:
            return {"skipped": True, "reason": "already sent this week"}
    ids = st.get("digest_ids") or []
    people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
    if not people:
        people = await _contacts({"department": {"$regex": "^IT$", "$options": "i"}, "is_active": {"$ne": False}})
    data = await digest_rows(st)
    if dry_run:
        wa, _s, lead, table = _digest_text(data, "there")
        return {"dry_run": True, "week": week, "warranties": len(data["warranties"]), "renewals": len(data["renewals"]), "would_notify": [{"employee_id": p["employee_id"], "name": p["name"]} for p in people], "preview": [wa], "items": [t[1] for t in table]}
    rows = []
    proc_settings = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "notify_whatsapp": 1, "notify_email": 1}) or {}
    for p in people:
        wa, subject, lead, table = _digest_text(data, (p.get("name") or "").split()[0].title() or "there")
        html = _html("Monday IT asset digest", lead, table, "Open IT Assets", f"{app_url()}/it-assets", "#0F766E")
        rows += await _dispatch(kind="asset_digest", pr={"pr_id": None, "number": week, "branch": ""}, people=[p], wa_text=wa, subject=subject, html=html, settings=proc_settings,
                                notif_title=f"Monday IT digest · {len(data['warranties'])} warranties · {len(data['renewals'])} renewals", notif_type="it_asset_digest", ref=("asset_digest", week))
    await db[DIGEST_LOG].insert_one({"log_id": str(uuid.uuid4()), "week": week, "at": _now(), "by": requested_by or "scheduler", "warranties": [a["tag"] for a in data["warranties"]], "renewals": [a["tag"] for a in data["renewals"]], "recipients": rows})
    await db.it_asset_settings.update_one({"key": "main"}, {"$set": {"digest_last_sent": {"week": week, "at": _now(), "by": requested_by or "scheduler", "sent": len(rows)}}}, upsert=True)
    return {"sent": len(rows), "week": week, "warranties": len(data["warranties"]), "renewals": len(data["renewals"]), "recipients": rows}


class DigestRunIn(BaseModel):
    dry_run: Optional[bool] = False


@router.get("/digest/status")
async def digest_status(request: Request):
    actor, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only IT / management")
    st = await get_settings()
    data = await digest_rows(st)
    last = await db[DIGEST_LOG].find_one({}, {"_id": 0}, sort=[("at", -1)])
    return {"warranties": data["warranties"], "renewals": data["renewals"], "last_sent": st.get("digest_last_sent"), "last_log": last, "enabled": st.get("digest_enabled", True), "hour_uae": st.get("digest_hour_uae")}


@router.post("/digest/run")
async def digest_run(body: DigestRunIn, request: Request):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    return await run_asset_digest(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id")))


@router.get("/lookup")
async def lookup_asset(request: Request, code: str = ""):
    """pt.310 Scan-to-Act — resolve a scanned QR / sticker text: asset URL, asset_id, tag, serial, IMEI or SIM number."""
    actor, caps = await _ctx(request)
    s = (code or "").strip()
    if not s:
        raise HTTPException(status_code=400, detail="Nothing to look up")
    m = re.search(r"/it-assets/([0-9a-fA-F-]{36})", s)
    key = m.group(1) if m else s
    rx = {"$regex": f"^{re.escape(key)}$", "$options": "i"}
    a = await db.it_assets.find_one({"$or": [{"asset_id": key}, {"tag": rx}, {"serial": rx}, {"imei": rx}, {"sim_number": rx}]}, {"_id": 0, "asset_id": 1})
    if not a:
        tag = key.upper()
        return {"found": False, "code": key, "suggest_tag": tag if TAG_RX.match(tag) else "", "can_add": caps["manage"]}
    return {"found": True, **(await get_asset(a["asset_id"], request))}


@router.get("/{asset_id}")
async def get_asset(asset_id: str, request: Request):
    actor, caps = await _ctx(request)
    a = await _get(asset_id, actor, caps)
    a = enrich(a, await get_settings())
    eid = str(actor.get("employee_id"))
    holder = (a.get("assigned_to") or {}).get("employee_id") == eid
    a["can_manage"] = caps["manage"]
    a["can_confirm"] = a["status"] == "pending_receipt" and ((a.get("pending_handover") or {}).get("to") or {}).get("employee_id") == eid
    a["can_add_photo"] = caps["manage"] or holder
    a["can_add_invoice"] = caps["manage"]
    a["can_report_damage"] = (caps["manage"] or holder) and a["status"] == "assigned"
    a["files"] = [_public_file(f, eid, caps) for f in await db[ASSET_FILES].find({"asset_id": asset_id, "deleted": {"$ne": True}}, {"_id": 0}).sort("at", 1).to_list(MAX_ASSET_FILES * 2)]
    return a


# ─────────────────────────────── write ───────────────────────────────
@router.post("")
async def create_asset(body: AssetIn, request: Request):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    t = _norm_type(body.type)
    tag = await _validate_tag(body.tag) if (body.tag or "").strip() else await next_tag(t)
    if (body.serial or "").strip() and await db.it_assets.find_one({"serial": {"$regex": f"^{re.escape(body.serial.strip())}$", "$options": "i"}}, {"_id": 1}):
        raise HTTPException(status_code=409, detail=f"Serial {body.serial.strip()} already exists")
    who = await _employee(body.assigned_to) if (body.assigned_to or "").strip() else None
    ts = _now()
    doc = {"asset_id": str(uuid.uuid4()), "tag": tag, "type": t, "brand": (body.brand or "").strip(), "model": (body.model or "").strip(), "serial": (body.serial or "").strip(), "imei": (body.imei or "").strip(),
           "sim_number": (body.sim_number or "").strip(), "phone_number": (body.phone_number or "").strip(), "specs": (body.specs or "").strip(), "condition": body.condition if body.condition in CONDITIONS else "good",
           "branch": (body.branch or (who or {}).get("branch_id") or str(actor.get("branch_id") or "")).upper(), "location": (body.location or "").strip(), "status": "assigned" if who else "in_stock",
           "assigned_to": who, "assigned_at": ts if who else None, "acknowledged_at": ts if who else None, "pending_handover": None, "purchase": _clean_purchase(body.purchase),
           "useful_life_years": body.useful_life_years, "depreciation_pct": body.depreciation_pct, "seats": body.seats, "notes": (body.notes or "").strip(), "ticket_id": None, "pr_id": None,
           "created_at": ts, "updated_at": ts, "created_by": _who(actor),
           "history": [_hist(actor, "created", f"Added to the register" + (f" — already in use by {who['name']}" if who else ""))]}
    await db.it_assets.insert_one(doc)
    return enrich({k: v for k, v in doc.items() if k != "_id"}, await get_settings())


@router.put("/{asset_id}")
async def update_asset(asset_id: str, body: AssetIn, request: Request):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    a = await _get(asset_id, actor, caps)
    t = _norm_type(body.type)
    tag = await _validate_tag(body.tag, exclude_id=asset_id) if (body.tag or "").strip() else a["tag"]
    upd = {"tag": tag, "type": t, "brand": (body.brand or "").strip(), "model": (body.model or "").strip(), "serial": (body.serial or "").strip(), "imei": (body.imei or "").strip(),
           "sim_number": (body.sim_number or "").strip(), "phone_number": (body.phone_number or "").strip(), "specs": (body.specs or "").strip(), "condition": body.condition if body.condition in CONDITIONS else a.get("condition"),
           "branch": (body.branch or a.get("branch") or "").upper(), "location": (body.location or "").strip(), "purchase": _clean_purchase(body.purchase), "useful_life_years": body.useful_life_years,
           "depreciation_pct": body.depreciation_pct, "seats": body.seats, "notes": (body.notes or "").strip(), "updated_at": _now()}
    changed = [k for k in upd if k not in ("updated_at",) and upd[k] != a.get(k)]
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": upd, "$push": {"history": _hist(actor, "edited", ", ".join(changed) or "no changes")}})
    return await get_asset(asset_id, request)


async def _notify(eid: str, title: str, message: str, asset_id: str):
    try:
        await create_notification(title=title, message=message, notification_type="it_asset", recipient_employee_id=eid, reference_type="asset", reference_id=asset_id)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[assets] notification failed: {e}")


class BulkAssignIn(BaseModel):
    asset_ids: List[str]
    to_employee_id: str
    note: Optional[str] = ""


@router.post("/bulk-assign")
async def bulk_assign(body: BulkAssignIn, request: Request):
    """pt.311 — hand several in-stock assets to one employee in one step: ONE message listing all items; they 'Confirm all'."""
    from routes.procurement_alerts import _contacts, _dispatch, _html, app_url
    actor, caps = await _ctx(request)
    _manage_only(caps)
    ids = list(dict.fromkeys([str(x) for x in body.asset_ids if str(x).strip()]))
    if not ids:
        raise HTTPException(status_code=400, detail="Select at least one asset")
    if len(ids) > 50:
        raise HTTPException(status_code=400, detail="Up to 50 assets per hand-over")
    rows = await db.it_assets.find({"asset_id": {"$in": ids}}, {"_id": 0, "history": 0}).to_list(60)
    if len(rows) != len(ids):
        raise HTTPException(status_code=404, detail="Some assets were not found")
    bad = [a["tag"] for a in rows if a["status"] not in ("in_stock", "pending_receipt")]
    if bad:
        raise HTTPException(status_code=400, detail="Only in-stock assets can be handed over — not " + ", ".join(bad[:5]))
    who = await _employee(body.to_employee_id)
    ts = _now()
    note = (body.note or "").strip()
    batch = str(uuid.uuid4())
    for a in rows:
        await db.it_assets.update_one({"asset_id": a["asset_id"]}, {"$set": {"status": "pending_receipt", "pending_handover": {"to": who, "by": _who(actor), "at": ts, "note": note, "batch": batch}, "updated_at": ts},
                                                                   "$push": {"history": _hist(actor, "handed_over", f"To {who['name']} (batch of {len(rows)}) — awaiting receipt confirmation" + (f": {note}" if note else ""))}})
    items = [f"{ASSET_TYPES[a['type']]['label']} {a['tag']}" + (f" ({' '.join(x for x in (a.get('brand'), a.get('model')) if x)})" if a.get("brand") or a.get("model") else "") for a in rows]
    first = (who.get("name") or "").split()[0].title() or "there"
    wa = f"📦 {len(rows)} IT items handed to you | Hi {first}, {actor.get('name') or 'IT'} handed over: " + "; ".join(items) + (f" | Note: {note}" if note else "") + " | Please open Nishka One → My Assets and tap 'Confirm all' once they are in your hands."
    html = _html(f"{len(rows)} IT items handed to you", f"{actor.get('name') or 'IT'} handed over the items below. Please confirm receipt in Nishka One → My Assets ('Confirm all').", [(a["tag"], i) for a, i in zip(rows, items)], "Open My Assets", f"{app_url()}/it-assets", "#0F766E")
    people = await _contacts({"employee_id": who["employee_id"]}, active_only=False)
    proc_settings = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "notify_whatsapp": 1, "notify_email": 1}) or {}
    sent = await _dispatch(kind="asset_bulk_handover", pr={"pr_id": None, "number": batch[:8], "branch": ""}, people=people, wa_text=wa, subject=f"[Nishka One] {len(rows)} IT items handed to you", html=html, settings=proc_settings,
                           notif_title=f"{len(rows)} IT items handed to you — please confirm", notif_type="it_asset", ref=("asset_batch", batch))
    return {"ok": True, "count": len(rows), "batch": batch, "to": who, "tags": [a["tag"] for a in rows], "notified": sent}


@router.post("/confirm-all")
async def confirm_all(body: NoteIn, request: Request):
    """pt.311 — the employee confirms every asset waiting for them in one tap."""
    actor, caps = await _ctx(request)
    eid = str(actor.get("employee_id"))
    rows = await db.it_assets.find({"status": "pending_receipt", "pending_handover.to.employee_id": eid}, {"_id": 0, "history": 0}).to_list(100)
    if not rows:
        raise HTTPException(status_code=400, detail="Nothing is waiting for your confirmation")
    ts = _now()
    by_handler: dict = {}
    for a in rows:
        ph = a.get("pending_handover") or {}
        await db.it_assets.update_one({"asset_id": a["asset_id"]}, {"$set": {"status": "assigned", "assigned_to": ph["to"], "assigned_at": ph.get("at") or ts, "acknowledged_at": ts, "pending_handover": None, "updated_at": ts,
                                                                             **({"condition": body.condition} if body.condition in CONDITIONS else {})},
                                                                   "$push": {"history": _hist(actor, "receipt_confirmed", (body.note or "").strip() or "Confirmed all pending items")}})
        hb = (ph.get("by") or {}).get("employee_id")
        if hb:
            by_handler.setdefault(hb, []).append(a["tag"])
        if a.get("ticket_id"):
            await db.tickets.update_one({"ticket_id": a["ticket_id"], "status": {"$ne": "closed"}}, {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc), "resolved_at": datetime.now(timezone.utc), "store_confirmed": True, "store_confirmed_by": eid,
                                                                                                             "resolution_notes": f"{ASSET_TYPES[a['type']]['label']} {a['tag']} handed over by IT and received by {actor.get('name') or eid}", "updated_at": datetime.now(timezone.utc)}})
        from routes.ticket_setup import receipt_confirmed
        await receipt_confirmed(a.get("pr_id"), eid, actor.get("name") or eid, f"{ASSET_TYPES[a['type']]['label']} {a['tag']}")
    for hb, tags in by_handler.items():
        await _notify(hb, f"{len(tags)} item{'s' if len(tags) != 1 else ''} received by {actor.get('name') or eid}", ", ".join(tags) + f" — now assigned to {actor.get('name') or eid}.", rows[0]["asset_id"])
    return {"ok": True, "confirmed": len(rows), "tags": [a["tag"] for a in rows]}


REMIND_EMPLOYEE_HOURS = 48       # first nudge after 48 h, then every 48 h
REMIND_IT_HOURS = 120            # alert IT after 5 days, then every 5 days


async def run_receipt_reminders(force: bool = False) -> dict:
    """pt.311 — hourly: unconfirmed hand-overs → nudge the employee (in-app + WhatsApp) every 48 h; after 5 days alert the IT
    person who handed it over + IT HOD. State lives on the asset: reminders.{employee_at, employee_count, it_at, it_count}."""
    from routes.procurement_alerts import _contacts, _dispatch, _html, app_url
    now = datetime.now(timezone.utc)
    rows = await db.it_assets.find({"status": "pending_receipt", "pending_handover.at": {"$exists": True}}, {"_id": 0, "history": 0}).to_list(500)
    proc_settings = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "notify_whatsapp": 1, "notify_email": 1}) or {}
    nudged, it_alerts, by_emp, by_it = 0, 0, {}, {}

    def _hours(iso):
        try:
            return (now - datetime.fromisoformat(iso)).total_seconds() / 3600
        except (TypeError, ValueError):
            return 0
    for a in rows:
        ph = a.get("pending_handover") or {}
        rem = a.get("reminders") or {}
        age = _hours(ph.get("at"))
        to = (ph.get("to") or {}).get("employee_id")
        if not to:
            continue
        due_emp = age >= REMIND_EMPLOYEE_HOURS and (not rem.get("employee_at") or _hours(rem["employee_at"]) >= REMIND_EMPLOYEE_HOURS)
        due_it = age >= REMIND_IT_HOURS and (not rem.get("it_at") or _hours(rem["it_at"]) >= REMIND_IT_HOURS)
        if force and not rem.get("employee_at"):
            due_emp = True
        if due_emp:
            by_emp.setdefault(to, []).append(a)
        if due_it:
            by_it.setdefault(((ph.get("by") or {}).get("employee_id") or "", to), []).append(a)
    for to, items in by_emp.items():
        people = await _contacts({"employee_id": to}, active_only=False)
        first = ((people[0]["name"] if people else "") or "").split()[0].title() or "there"
        tags = "; ".join(f"{ASSET_TYPES[a['type']]['label']} {a['tag']}" for a in items)
        days = max(int(_hours((a.get("pending_handover") or {}).get("at")) // 24) for a in items)
        wa = f"⏳ Please confirm receipt · {len(items)} IT item{'s' if len(items) != 1 else ''} | Hi {first}, {tags} {'were' if len(items) != 1 else 'was'} handed to you {days} day{'s' if days != 1 else ''} ago and still shows as unconfirmed. Open Nishka One → My Assets and tap Confirm (or tell IT if you never received it)."
        html = _html("Please confirm receipt", f"The item{'s' if len(items) != 1 else ''} below {'were' if len(items) != 1 else 'was'} handed to you {days} day{'s' if days != 1 else ''} ago and still await{'s' if len(items) == 1 else ''} your confirmation.", [(a["tag"], f"{ASSET_TYPES[a['type']]['label']} · handed by {((a.get('pending_handover') or {}).get('by') or {}).get('name') or 'IT'} on {_ddmmyyyy((a.get('pending_handover') or {}).get('at'))}") for a in items], "Open My Assets", f"{app_url()}/it-assets", "#D97706")
        sent = await _dispatch(kind="asset_receipt_nudge", pr={"pr_id": None, "number": items[0]["tag"], "branch": ""}, people=people, wa_text=wa, subject="[Nishka One] Please confirm receipt of your IT items", html=html, settings={**proc_settings, "notify_email": False},
                               notif_title=f"Please confirm receipt · {len(items)} IT item{'s' if len(items) != 1 else ''}", notif_type="it_asset", ref=("asset", items[0]["asset_id"]))
        ts = _now()
        for a in items:
            await db.it_assets.update_one({"asset_id": a["asset_id"]}, {"$set": {"reminders.employee_at": ts}, "$inc": {"reminders.employee_count": 1}, "$push": {"history": {"at": ts, "by": {"employee_id": "system", "name": "Nishka One"}, "action": "reminder_sent", "note": f"Receipt reminder to {to}" + (f" ({sent[0]['whatsapp']})" if sent else "")}}})
        nudged += len(items)
    routing = await db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0, "level_2": 1, "level_1": 1}) or {}
    hod_ids = [x for x in [((routing.get("level_2") or {}).get("employee_id"))] if x]  # IT Head = helpdesk escalation level 2
    for (handler, to), items in by_it.items():
        ids = [x for x in {handler, *hod_ids} if x]
        people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
        if not people:
            people = await _contacts({"department": {"$regex": "^IT$", "$options": "i"}})
        who = ((items[0].get("pending_handover") or {}).get("to") or {}).get("name") or to
        days = max(int(_hours((a.get("pending_handover") or {}).get("at")) // 24) for a in items)
        tags = "; ".join(f"{ASSET_TYPES[a['type']]['label']} {a['tag']}" for a in items)
        wa = f"🚩 Hand-over unconfirmed {days} days · {who} | {tags} handed to {who} still not confirmed after {days} days despite reminders. Please check with them — re-assign or return to stock in IT Assets if it never reached them."
        html = _html(f"Hand-over unconfirmed — {who}", f"{tags} handed to {who} {days} days ago still await confirmation despite reminders.", [(a["tag"], f"handed by {((a.get('pending_handover') or {}).get('by') or {}).get('name') or 'IT'} on {_ddmmyyyy((a.get('pending_handover') or {}).get('at'))}") for a in items], "Open IT Assets", f"{app_url()}/it-assets", "#DC2626")
        await _dispatch(kind="asset_receipt_escalation", pr={"pr_id": None, "number": items[0]["tag"], "branch": ""}, people=people, wa_text=wa, subject=f"[Nishka One] Hand-over unconfirmed {days} days — {who}", html=html, settings=proc_settings,
                        notif_title=f"Hand-over unconfirmed {days} days · {who}", notif_type="it_asset", ref=("asset", items[0]["asset_id"]))
        ts = _now()
        for a in items:
            await db.it_assets.update_one({"asset_id": a["asset_id"]}, {"$set": {"reminders.it_at": ts}, "$inc": {"reminders.it_count": 1}, "$push": {"history": {"at": ts, "by": {"employee_id": "system", "name": "Nishka One"}, "action": "it_alerted", "note": f"IT alerted — unconfirmed {days} days"}}})
        it_alerts += len(items)
    return {"checked": len(rows), "nudged": nudged, "it_alerts": it_alerts}


@router.post("/reminders/run")
async def reminders_run(request: Request):
    """Manual trigger (IT): sends any due receipt reminders / IT alerts now; first nudge is forced for anything pending."""
    actor, caps = await _ctx(request)
    _manage_only(caps)
    return await run_receipt_reminders(force=True)


@router.post("/{asset_id}/assign")
async def assign_asset(asset_id: str, body: AssignIn, request: Request):
    """IT hands the asset to an employee → they must confirm receipt before it counts as theirs."""
    actor, caps = await _ctx(request)
    _manage_only(caps)
    a = await _get(asset_id, actor, caps)
    if a["status"] not in ("in_stock", "pending_receipt"):
        raise HTTPException(status_code=400, detail=f"Only an in-stock asset can be handed over (this one is {STATUSES.get(a['status'], a['status']).lower()})")
    _res = a.get("reservation") or {}
    if _res.get("ticket_id"):  # pt.339 — set aside for a ticket: hand it over from that ticket, or release it there first
        _t = await db.tickets.find_one({"ticket_id": _res["ticket_id"]}, {"_id": 0, "for_employee": 1, "created_by": 1})
        _ben = str(((_t or {}).get("for_employee") or {}).get("employee_id") or (_t or {}).get("created_by") or "")
        if _ben != str(body.to_employee_id):
            raise HTTPException(status_code=409, detail=f"{a['tag']} is reserved for {_res.get('ticket_number') or _res['ticket_id']} ({_res.get('by_name') or 'IT'}, {str(_res.get('at') or '')[:10]}) — release it from that ticket first")
    who = await _employee(body.to_employee_id)
    ts = _now()
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": "pending_receipt", "reservation": None, "pending_handover": {"to": who, "by": _who(actor), "at": ts, "note": (body.note or "").strip()}, "updated_at": ts},
                                                             "$push": {"history": _hist(actor, "handed_over", f"To {who['name']} — awaiting receipt confirmation" + (f": {body.note.strip()}" if (body.note or '').strip() else ""))}})
    await _notify(who["employee_id"], f"{ASSET_TYPES[a['type']]['label']} {a['tag']} handed to you",
                  f"{actor.get('name') or 'IT'} handed over {a.get('brand', '')} {a.get('model', '')} ({a['tag']}). Please confirm you received it in Nishka One → My Assets.", asset_id)
    if a.get("ticket_id"):
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": a["ticket_id"], "action": "asset_handed_over", "old_value": "", "new_value": a["tag"], "performed_by": str(actor.get("employee_id")),
                                             "performed_by_name": actor.get("name") or "", "details": f"{ASSET_TYPES[a['type']]['label']} {a['tag']} handed over to {who['name']} — awaiting their confirmation", "created_at": datetime.now(timezone.utc)})
    return await get_asset(asset_id, request)


@router.post("/{asset_id}/transfer")
async def transfer_asset(asset_id: str, body: AssignIn, request: Request):
    """pt.309 — one step: move an assigned asset from its holder to someone else; only the new holder confirms."""
    actor, caps = await _ctx(request)
    _manage_only(caps)
    a = await _get(asset_id, actor, caps)
    if a["status"] not in ("assigned", "pending_receipt"):
        raise HTTPException(status_code=400, detail="Only an assigned asset can be transferred (use Hand over for stock)")
    prev = a.get("assigned_to") or (a.get("pending_handover") or {}).get("to") or {}
    who = await _employee(body.to_employee_id)
    if who["employee_id"] == prev.get("employee_id"):
        raise HTTPException(status_code=400, detail=f"{who['name']} already holds this asset")
    ts = _now()
    label = ASSET_TYPES[a["type"]]["label"]
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": "pending_receipt", "assigned_to": None, "assigned_at": None, "acknowledged_at": None, "updated_at": ts,
                                                                     "pending_handover": {"to": who, "by": _who(actor), "at": ts, "note": (body.note or "").strip(), "from": prev or None}},
                                                             "$push": {"history": _hist(actor, "transferred", f"From {prev.get('name') or 'stock'} to {who['name']} — awaiting receipt confirmation" + (f": {body.note.strip()}" if (body.note or '').strip() else ""))}})
    await _notify(who["employee_id"], f"{label} {a['tag']} transferred to you", f"{actor.get('name') or 'IT'} is moving {a.get('brand', '')} {a.get('model', '')} ({a['tag']}) from {prev.get('name') or 'stock'} to you. Please confirm receipt in Nishka One → My Assets.", asset_id)
    if prev.get("employee_id"):
        await _notify(prev["employee_id"], f"{label} {a['tag']} reassigned", f"{a['tag']} is being transferred to {who['name']} by {actor.get('name') or 'IT'}. It no longer counts against you once they confirm.", asset_id)
    return await get_asset(asset_id, request)


@router.post("/{asset_id}/confirm-receipt")
async def confirm_receipt(asset_id: str, body: NoteIn, request: Request):
    """The employee confirms the asset is in their hands → it is now theirs; a linked Helpdesk ticket closes."""
    actor, caps = await _ctx(request)
    a = await _get(asset_id, actor, caps)
    ph = a.get("pending_handover") or {}
    eid = str(actor.get("employee_id"))
    if a["status"] != "pending_receipt" or (ph.get("to") or {}).get("employee_id") != eid:
        raise HTTPException(status_code=403, detail="This asset is not waiting for your confirmation")
    ts = _now()
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": "assigned", "assigned_to": ph["to"], "assigned_at": ph.get("at") or ts, "acknowledged_at": ts, "pending_handover": None, "updated_at": ts,
                                                                     **({"condition": body.condition} if body.condition in CONDITIONS else {})},
                                                             "$push": {"history": _hist(actor, "receipt_confirmed", (body.note or "").strip())}})
    handed_by = (ph.get("by") or {}).get("employee_id")
    if handed_by:
        await _notify(handed_by, f"{a['tag']} received by {actor.get('name') or eid}", f"{ASSET_TYPES[a['type']]['label']} {a['tag']} is now assigned to {actor.get('name') or eid}.", asset_id)
    if a.get("ticket_id"):
        t = await db.tickets.find_one({"ticket_id": a["ticket_id"]}, {"_id": 0, "status": 1, "assigned_to": 1, "ticket_number": 1})
        if t and t.get("status") != "closed":
            now = datetime.now(timezone.utc)
            label = ASSET_TYPES[a["type"]]["label"]
            await db.tickets.update_one({"ticket_id": a["ticket_id"]}, {"$set": {"status": "closed", "closed_at": now, "resolved_at": now, "resolved_by": handed_by or eid, "store_confirmed": True, "store_confirmed_at": now,
                                                                                "store_confirmed_by": eid, "resolution_notes": f"{label} {a['tag']} handed over by IT and received by {actor.get('name') or eid}", "updated_at": now,
                                                                                "linked_asset": {"asset_id": asset_id, "tag": a["tag"], "type_label": label}}})
            await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": a["ticket_id"], "action": "asset_received_closed", "old_value": t.get("status"), "new_value": "closed", "performed_by": eid,
                                                 "performed_by_name": actor.get("name") or "", "details": f"{label} {a['tag']} received — ticket closed", "created_at": now})
            if t.get("assigned_to"):
                await _notify(t["assigned_to"], f"{t.get('ticket_number')} closed", f"{actor.get('name') or eid} confirmed receipt of {a['tag']}; the ticket is closed.", asset_id)
    from routes.ticket_setup import receipt_confirmed   # the device setup ticket of this purchase closes when its receiver confirms
    await receipt_confirmed(a.get("pr_id"), eid, actor.get("name") or eid, f"{ASSET_TYPES[a['type']]['label']} {a['tag']}")
    return await get_asset(asset_id, request)


@router.post("/{asset_id}/return")
async def return_asset(asset_id: str, body: NoteIn, request: Request):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    a = await _get(asset_id, actor, caps)
    if a["status"] not in ("assigned", "pending_receipt", "in_repair"):
        raise HTTPException(status_code=400, detail="Only an assigned (or in-repair) asset can be returned to stock")
    prev = (a.get("assigned_to") or (a.get("pending_handover") or {}).get("to") or {}).get("name") or "—"
    ts = _now()
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": "in_stock", "assigned_to": None, "pending_handover": None, "assigned_at": None, "acknowledged_at": None, "updated_at": ts,
                                                                     **({"condition": body.condition} if body.condition in CONDITIONS else {})},
                                                             "$push": {"history": _hist(actor, "returned", f"Returned to stock from {prev}" + (f": {body.note.strip()}" if (body.note or '').strip() else ""))}})
    return await get_asset(asset_id, request)


async def close_repair_for_ticket(ticket_id: str, actor_id: str, actor_name: str, how: str) -> Optional[dict]:
    """pt.315 — Repair auto-close: when the Helpdesk ticket raised by a damage report is resolved / closed,
    the asset goes back to Assigned (or In stock) by itself and the holder is told."""
    a = await db.it_assets.find_one({"status": "in_repair", "damage_ticket.ticket_id": ticket_id}, {"_id": 0})
    if not a:
        return None
    back = "assigned" if a.get("assigned_to") else "in_stock"
    ts = _now()
    tn = (a.get("damage_ticket") or {}).get("ticket_number") or ticket_id
    actor = {"employee_id": actor_id or "system", "name": actor_name or "Nishka One"}
    await db.it_assets.update_one({"asset_id": a["asset_id"]}, {"$set": {"status": back, "damage_ticket": None, "last_repair": {"ticket_id": ticket_id, "ticket_number": tn, "closed_at": ts, "by": _who(actor)}, "updated_at": ts},
                                                                 "$push": {"history": _hist(actor, "repair_done", f"Ticket {tn} {how} — back to {'assigned' if back == 'assigned' else 'stock'} automatically")}})
    holder = (a.get("assigned_to") or {}).get("employee_id") if isinstance(a.get("assigned_to"), dict) else a.get("assigned_to")
    if holder:
        await _notify(str(holder), f"Repair done · {a['tag']}", f"Ticket {tn} is {how}. {a.get('item') or a.get('type') or 'Your asset'} {a['tag']} is back on your name as Assigned.", a["asset_id"])
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "asset_repair_closed", "old_value": "in_repair", "new_value": back, "performed_by": "system",
                                         "performed_by_name": "Nishka One", "details": f"IT Assets: {a['tag']} back to '{back.replace('_', ' ')}' automatically", "created_at": datetime.now(timezone.utc)})
    return {"asset_id": a["asset_id"], "tag": a["tag"], "status": back}


@router.post("/{asset_id}/repair")
async def repair_asset(asset_id: str, body: NoteIn, request: Request):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    a = await _get(asset_id, actor, caps)
    if a["status"] in ("retired", "lost"):
        raise HTTPException(status_code=400, detail="A retired asset cannot go for repair")
    ts = _now()
    if a["status"] == "in_repair":
        back = "assigned" if a.get("assigned_to") else "in_stock"
        await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": back, "damage_ticket": None, "updated_at": ts}, "$push": {"history": _hist(actor, "repair_done", (body.note or "").strip())}})
    else:
        await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": "in_repair", "updated_at": ts}, "$push": {"history": _hist(actor, "sent_for_repair", (body.note or "").strip())}})
    return await get_asset(asset_id, request)


@router.post("/{asset_id}/retire")
async def retire_asset(asset_id: str, body: NoteIn, request: Request):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    await _get(asset_id, actor, caps)
    if not (body.note or "").strip():
        raise HTTPException(status_code=400, detail="A reason is required (e.g. beyond repair, sold, lost)")
    lost = "lost" in body.note.lower() or "stolen" in body.note.lower()
    ts = _now()
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": "lost" if lost else "retired", "assigned_to": None, "pending_handover": None, "retired_at": ts, "updated_at": ts},
                                                             "$push": {"history": _hist(actor, "retired", body.note.strip())}})
    return await get_asset(asset_id, request)


@router.delete("/{asset_id}")
async def delete_asset(asset_id: str, request: Request):
    actor, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Only an admin can delete an asset record (retire it instead)")
    await _get(asset_id, actor, caps)
    await db.it_assets.delete_one({"asset_id": asset_id})
    await db[ASSET_FILES].update_many({"asset_id": asset_id}, {"$set": {"deleted": True, "deleted_at": _now()}})
    return {"success": True}


# ─────────────────────────────── pt.310 — photos & invoice (Emergent object storage) ───────────────────────────────
ASSET_FILES = "it_asset_files"
MAX_ASSET_FILES = 5
FILE_MAX_MB = 10
FILE_EXT = {"photo": {"jpg", "jpeg", "png", "webp", "heic", "heif"}, "invoice": {"pdf", "jpg", "jpeg", "png", "webp", "heic", "heif"}}


def _public_file(f: dict, eid: str, caps: dict) -> dict:
    return {"file_id": f["file_id"], "kind": f.get("kind") or "photo", "name": f.get("name"), "size": f.get("size"), "content_type": f.get("content_type"), "at": f.get("at"),
            "uploaded_by": f.get("uploaded_by"), "is_image": str(f.get("content_type") or "").startswith("image/"),
            "can_delete": caps["manage"] or (f.get("uploaded_by") or {}).get("employee_id") == eid}


async def _store_file(a: dict, actor: dict, caps: dict, file: UploadFile, kind: str, enforce_limit: bool = True) -> tuple:
    """Validate + push one photo / invoice to object storage; returns (file doc, raw bytes)."""
    import mimetypes
    from fastapi.concurrency import run_in_threadpool
    from helpers import object_storage
    asset_id = a["asset_id"]
    eid = str(actor.get("employee_id"))
    kind = kind if kind in FILE_EXT else "photo"
    holder = (a.get("assigned_to") or {}).get("employee_id") == eid or ((a.get("pending_handover") or {}).get("to") or {}).get("employee_id") == eid
    if kind == "invoice" and not caps["manage"]:
        raise HTTPException(status_code=403, detail="Only the IT team can attach the invoice")
    if not (caps["manage"] or holder):
        raise HTTPException(status_code=403, detail="Only IT or the person holding this asset can add photos")
    if enforce_limit and await db[ASSET_FILES].count_documents({"asset_id": asset_id, "deleted": {"$ne": True}}) >= MAX_ASSET_FILES:
        raise HTTPException(status_code=400, detail=f"Maximum {MAX_ASSET_FILES} files per asset — remove one first")
    ext = (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if ext not in FILE_EXT[kind]:
        raise HTTPException(status_code=400, detail=("Photos: jpg, png, webp or heic" if kind == "photo" else "Invoice: PDF or a photo (jpg, png, webp, heic)"))
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > FILE_MAX_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {FILE_MAX_MB} MB")
    file_id = str(uuid.uuid4())
    ctype = file.content_type or mimetypes.guess_type(file.filename or "")[0] or "application/octet-stream"
    path = f"{object_storage.APP_NAME}/assets/{asset_id}/{file_id}.{ext}"
    stored = await run_in_threadpool(object_storage.put_object, path, data, ctype)
    if not stored:
        raise HTTPException(status_code=503, detail="File storage is unavailable right now — please try again shortly")
    doc = {"file_id": file_id, "asset_id": asset_id, "kind": kind, "name": (file.filename or f"{kind}.{ext}")[:140], "size": len(data), "content_type": ctype,
           "storage_path": stored.get("path") or path, "uploaded_by": _who(actor), "at": _now(), "deleted": False}
    await db[ASSET_FILES].insert_one(doc)
    return doc, data


@router.post("/{asset_id}/files")
async def upload_asset_file(asset_id: str, request: Request, file: UploadFile = File(...), kind: str = "photo"):
    """Device photo (IT or the current holder, e.g. to report damage) or the purchase invoice (IT only). Max 5 files per asset."""
    actor, caps = await _ctx(request)
    a = await _get(asset_id, actor, caps)
    doc, _data = await _store_file(a, actor, caps, file, kind)
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"updated_at": _now()}, "$push": {"history": _hist(actor, "invoice_added" if doc["kind"] == "invoice" else "photo_added", doc["name"])}})
    return _public_file(doc, str(actor.get("employee_id")), caps)


@router.post("/{asset_id}/damage")
async def report_damage(asset_id: str, request: Request, file: Optional[UploadFile] = File(None), description: str = Form("")):
    """pt.311 — the holder (or IT) flags damage with a photo → Helpdesk ticket (IT Hardware, photo attached, asset linked),
    asset goes to 'In repair', IT is notified."""
    import base64
    from routes.tickets import create_ticket, TicketCreate
    from routes.procurement_alerts import _contacts, _dispatch, _html, app_url
    actor, caps = await _ctx(request)
    a = await _get(asset_id, actor, caps)
    if file is None or not file.filename:
        raise HTTPException(status_code=400, detail="Please add a photo of the damage")
    eid = str(actor.get("employee_id"))
    holder = (a.get("assigned_to") or {}).get("employee_id") == eid or ((a.get("pending_handover") or {}).get("to") or {}).get("employee_id") == eid
    if not (holder or caps["manage"]):
        raise HTTPException(status_code=403, detail="Only the person holding this asset (or IT) can report damage")
    if a["status"] in ("retired", "lost"):
        raise HTTPException(status_code=400, detail="This asset is already retired")
    if a["status"] == "in_repair" and (a.get("damage_ticket") or {}).get("ticket_number"):
        raise HTTPException(status_code=400, detail=f"Damage already reported — ticket {a['damage_ticket']['ticket_number']} is with IT")
    desc = (description or "").strip()
    if len(desc) < 5:
        raise HTTPException(status_code=400, detail="Please describe the damage (a few words)")
    doc, data = await _store_file(a, actor, caps, file, "photo", enforce_limit=False)
    label = ASSET_TYPES[a["type"]]["label"]
    item = " ".join(x for x in (a.get("brand"), a.get("model")) if x) or label
    type_code = "ITH009" if a["type"] in ("laptop", "desktop", "monitor", "tablet") else "ITH006" if a["type"] == "printer" else "ITH008" if a["type"] == "network" else "ITH999"
    store_id = actor.get("branch_id") or a.get("branch") or "HO"
    if not await db.branches.find_one({"branch_id": store_id}, {"_id": 1}):
        store_id = a.get("branch") if await db.branches.find_one({"branch_id": a.get("branch")}, {"_id": 1}) else "HO"
    body = TicketCreate(title=f"Damage reported — {label} {a['tag']}", category="it_hardware", type_code=type_code, store_id=store_id, device_id=a["tag"], device_name=f"{label} {item}",
                        description=f"{desc}\n\nAsset: {a['tag']} · {item}" + (f" · SN {a['serial']}" if a.get("serial") else "") + f"\nHolder: {actor.get('name') or eid} ({eid})\nReported from IT Assets — photo attached. Asset is now marked 'In repair'.",
                        attachments=[{"name": doc["name"], "type": doc["content_type"], "base64": f"data:{doc['content_type']};base64," + base64.b64encode(data).decode()}])
    res = await create_ticket(body, created_by=eid)
    t = res["ticket"]
    ts = _now()
    routing = await db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0}) or {}
    from routes.ticket_type_route import level_1_person   # pt.639 — several Level 1 people share the new tickets
    l1, l2 = await level_1_person(routing, t), routing.get("level_2") or {}
    if t.get("status") == "pending_approval":
        # damage to company equipment goes straight to IT — no store / HOD approval round-trip
        upd = {"status": "assigned" if l1.get("employee_id") else "open", "pending_approval_by": None, "pending_approval_by_name": None, "approved_at": datetime.now(timezone.utc), "approved_by": "system", "updated_at": datetime.now(timezone.utc)}
        if l1.get("employee_id"):
            upd.update({"assigned_to": l1["employee_id"], "assigned_to_name": l1.get("employee_name") or "", "assigned_at": datetime.now(timezone.utc)})
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": upd})
        t.update(upd)
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "auto_approved", "old_value": "pending_approval", "new_value": upd["status"], "performed_by": "system",
                                             "performed_by_name": "Nishka One", "details": "Damage report from IT Assets — sent straight to IT" + (f" ({l1.get('employee_name')})" if l1.get("employee_name") else ""), "created_at": datetime.now(timezone.utc)})
    ref = {"ticket_id": t["ticket_id"], "ticket_number": t["ticket_number"], "at": ts, "by": _who(actor), "description": desc[:300], "file_id": doc["file_id"]}
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": "in_repair", "damage_ticket": ref, "updated_at": ts},
                                                             "$push": {"history": _hist(actor, "damage_reported", f"{desc[:200]} — ticket {t['ticket_number']}")}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "asset_linked", "old_value": "", "new_value": a["tag"], "performed_by": eid,
                                         "performed_by_name": actor.get("name") or "", "details": f"{label} {a['tag']} marked 'In repair' in IT Assets", "created_at": datetime.now(timezone.utc)})
    it_ids = [x for x in {t.get("assigned_to"), l1.get("employee_id"), l2.get("employee_id")} if x and x != eid]
    people = await _contacts({"employee_id": {"$in": it_ids}}) if it_ids else []
    if not people:
        people = await _contacts({"department": {"$regex": "^IT$", "$options": "i"}})
    if people:
        wa = f"🔧 Damage reported · {a['tag']} | {actor.get('name') or eid} reported: {desc[:160]} | {label} {item} — ticket {t['ticket_number']} raised with the photo attached; the asset is now 'In repair'. Open Helpdesk to act."
        html = _html(f"Damage reported — {a['tag']}", f"{actor.get('name') or eid} reported damage on {label} {item} ({a['tag']}). Ticket {t['ticket_number']} has the photo attached.", [("Damage", desc[:300]), ("Asset", f"{a['tag']} · {item}"), ("Ticket", t["ticket_number"])], "Open ticket", f"{app_url()}/tickets/{t['ticket_id']}", "#0F766E")
        proc_settings = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "notify_whatsapp": 1, "notify_email": 1}) or {}
        await _dispatch(kind="asset_damage", pr={"pr_id": None, "number": a["tag"], "branch": a.get("branch") or ""}, people=people, wa_text=wa, subject=f"[Nishka One] Damage reported — {a['tag']} · {t['ticket_number']}", html=html, settings=proc_settings,
                        notif_title=f"Damage reported · {a['tag']}", notif_type="ticket", ref=("ticket", t["ticket_id"]))
    out = await get_asset(asset_id, request)
    out["ticket"] = {"ticket_id": t["ticket_id"], "ticket_number": t["ticket_number"], "assigned_to_name": t.get("assigned_to_name")}
    return out


@router.get("/files/{file_id}")
async def asset_file(file_id: str, request: Request, download: int = 0):
    """Streams a photo / invoice — same visibility as the asset; works with the `?_tk=` download token for <img> / new-tab."""
    from fastapi.concurrency import run_in_threadpool
    from fastapi.responses import Response
    from helpers import object_storage
    actor, caps = await _ctx(request)
    f = await db[ASSET_FILES].find_one({"file_id": file_id, "deleted": {"$ne": True}}, {"_id": 0})
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    await _get(f["asset_id"], actor, caps)
    res = await run_in_threadpool(object_storage.get_object, f["storage_path"])
    if not res:
        raise HTTPException(status_code=404, detail="File is not available in storage")
    content, ctype = res
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", f.get("name") or "file")
    return Response(content=content, media_type=f.get("content_type") or ctype, headers={"Content-Disposition": f'{"attachment" if download else "inline"}; filename="{safe}"', "Cache-Control": "private, max-age=600"})


@router.delete("/{asset_id}/files/{file_id}")
async def delete_asset_file(asset_id: str, file_id: str, request: Request):
    actor, caps = await _ctx(request)
    await _get(asset_id, actor, caps)
    f = await db[ASSET_FILES].find_one({"file_id": file_id, "asset_id": asset_id, "deleted": {"$ne": True}}, {"_id": 0})
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    if not (caps["manage"] or (f.get("uploaded_by") or {}).get("employee_id") == str(actor.get("employee_id"))):
        raise HTTPException(status_code=403, detail="Only IT or the person who added this file can remove it")
    await db[ASSET_FILES].update_one({"file_id": file_id}, {"$set": {"deleted": True, "deleted_at": _now()}})
    await db.it_assets.update_one({"asset_id": asset_id}, {"$push": {"history": _hist(actor, "file_removed", f.get("name") or "")}})
    return {"ok": True}


# ─────────────────────────────── Procurement hook ───────────────────────────────
async def create_assets_from_grn(pr: dict, po: dict, grn: dict, actor: dict, asset_type: Optional[str] = None) -> List[dict]:
    """IT & Electronics goods (pt.515: and furniture lines marked as assets) received → one asset per unit lands in stock with its PR / PO / supplier / cost."""
    created = []
    for gl in grn.get("lines") or []:
        qty = int(float(gl.get("received_qty") or 0))
        if qty <= 0:
            continue
        t = asset_type or detect_type(gl.get("description") or "")
        for _ in range(min(qty, 50)):
            tag = await next_tag(t)
            ts = _now()
            doc = {"asset_id": str(uuid.uuid4()), "tag": tag, "type": t, "brand": "", "model": (gl.get("description") or "")[:80], "serial": "", "imei": "", "sim_number": "", "phone_number": "", "specs": "", "condition": "new",
                   "branch": str(po.get("branch") or pr.get("branch") or "").upper(), "location": "Store" if t == "furniture" else "IT store", "status": "in_stock", "assigned_to": None, "assigned_at": None, "acknowledged_at": None, "pending_handover": None,
                   "purchase": {"date": (grn.get("received_at") or ts)[:10], "cost": _r2(gl.get("unit_price")), "supplier": (po.get("supplier") or {}).get("name") or grn.get("supplier_name") or "", "invoice_no": "",
                                "po_number": po.get("number") or "", "pr_number": pr.get("number") or "", "warranty_until": None, "grn_number": grn.get("number")},
                   "useful_life_years": None, "notes": f"Received via {grn.get('number')} against {po.get('number')} for {pr.get('number')}" + (f" (Helpdesk {pr.get('ticket_number')})" if pr.get("ticket_number") else ""),
                   "ticket_id": pr.get("ticket_id"), "pr_id": pr.get("pr_id"), "created_at": ts, "updated_at": ts, "created_by": _who(actor),
                   "history": [_hist(actor, "received", f"Goods receipt {grn.get('number')} · {po.get('number')} · {(po.get('supplier') or {}).get('name') or ''}")]}
            await db.it_assets.insert_one(doc)
            created.append({"asset_id": doc["asset_id"], "tag": tag, "type": t, "line_id": gl.get("line_id")})
    return created
