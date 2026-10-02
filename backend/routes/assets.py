"""pt.308 — IT Asset Management: register (laptops, desktops, mobiles, SIMs, cameras…), hand-over with receipt
confirmation, return / repair / retire, depreciation + warranty, per-type / per-person summaries, Excel import/export,
and the link from Procurement (GRN → asset in stock) to the Helpdesk ticket (collect → confirm → closed)."""
import io
import re
import uuid
import logging
from datetime import datetime, timezone, date, timedelta
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Request, UploadFile, File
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
    "other": {"label": "Other", "prefix": "AST", "life": 3},
}
TYPE_ALIASES = {"notebook": "laptop", "macbook": "laptop", "pc": "desktop", "computer": "desktop", "cpu": "desktop", "screen": "monitor", "display": "monitor",
                "phone": "mobile", "smartphone": "mobile", "iphone": "mobile", "ipad": "tablet", "cctv": "camera", "scanner": "printer", "router": "network",
                "switch": "network", "access point": "network", "sim card": "sim", "simcard": "sim", "pos terminal": "pos", "till": "pos"}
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


def enrich(a: dict) -> dict:
    """Age, straight-line book value, warranty state — computed on read so they are always current."""
    a = dict(a)
    meta = ASSET_TYPES.get(a.get("type") or "other", ASSET_TYPES["other"])
    a["type_label"] = meta["label"]
    a["status_label"] = STATUSES.get(a.get("status") or "", a.get("status") or "")
    p = a.get("purchase") or {}
    cost = _r2(p.get("cost"))
    today = date.today()
    age = None
    if p.get("date"):
        try:
            d0 = datetime.strptime(p["date"][:10], "%Y-%m-%d").date()
            age = round((today - d0).days / 365.25, 2)
        except ValueError:
            age = None
    life = a.get("useful_life_years") if a.get("useful_life_years") is not None else meta["life"]
    if cost and age is not None and life:
        book = _r2(cost * max(0.0, 1 - age / float(life)))
    else:
        book = cost
    a["age_years"] = age
    a["useful_life_years"] = life
    a["book_value"] = book if a.get("status") not in ("retired", "lost") else 0.0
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
    return {"assets": [enrich(a) for a in rows], "count": len(rows)}


@router.get("/summary")
async def summary(request: Request):
    actor, caps = await _ctx(request)
    rows = [enrich(a) for a in await db.it_assets.find(_scope(actor, caps), {"_id": 0, "history": 0}).to_list(5000)]
    live = [a for a in rows if a["status"] not in ("retired", "lost")]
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
    }


@router.get("/my")
async def my_assets(request: Request):
    actor, caps = await _ctx(request)
    eid = str(actor.get("employee_id"))
    rows = await db.it_assets.find({"$or": [{"assigned_to.employee_id": eid}, {"pending_handover.to.employee_id": eid}], "status": {"$nin": ["retired", "lost"]}}, {"_id": 0, "history": 0}).sort("type", 1).to_list(200)
    rows = [enrich(a) for a in rows]
    return {"assets": rows, "pending": [a for a in rows if a["status"] == "pending_receipt"], "count": len([a for a in rows if a["status"] == "assigned"])}


@router.get("/for-ticket/{ticket_id}")
async def assets_for_ticket(ticket_id: str, request: Request):
    """Assets bought for a Helpdesk ticket — visible to IT, admins and the ticket's creator."""
    actor, caps = await _ctx(request)
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "created_by": 1, "created_by_name": 1, "assigned_to": 1})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    eid = str(actor.get("employee_id"))
    if not (caps["manage"] or t.get("created_by") == eid or t.get("assigned_to") == eid):
        raise HTTPException(status_code=403, detail="Not your ticket")
    rows = await db.it_assets.find({"ticket_id": ticket_id}, {"_id": 0, "history": 0}).sort("tag", 1).to_list(50)
    return {"assets": [enrich(a) for a in rows], "creator": {"employee_id": t.get("created_by"), "name": t.get("created_by_name")}}


@router.get("/export.xlsx")
async def export_xlsx(request: Request):
    actor, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only IT / management can export the register")
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    rows = [enrich(a) for a in await db.it_assets.find({}, {"_id": 0, "history": 0}).sort([("type", 1), ("tag", 1)]).to_list(5000)]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Assets"
    heads = ["Asset Tag", "Type", "Brand", "Model", "Serial No", "IMEI", "SIM Number", "Phone Number", "Branch", "Location", "Status", "Condition", "Assigned To (ID)", "Assigned To (Name)", "Department",
             "Purchase Date", "Cost (AED)", "Book Value (AED)", "Age (years)", "Supplier", "Invoice No", "PO Number", "PR Number", "Warranty Until", "Warranty", "Notes"]
    ws.append(heads)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0F766E")
    for a in rows:
        p = a.get("purchase") or {}
        who = a.get("assigned_to") or {}
        ws.append([a.get("tag"), a["type_label"], a.get("brand"), a.get("model"), a.get("serial"), a.get("imei"), a.get("sim_number"), a.get("phone_number"), a.get("branch"), a.get("location"), a["status_label"], a.get("condition"),
                   who.get("employee_id"), who.get("name"), who.get("department"), _ddmmyyyy(p.get("date")), p.get("cost"), a["book_value"], a.get("age_years"), p.get("supplier"), p.get("invoice_no"), p.get("po_number"), p.get("pr_number"),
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
               "Purchase Date (DD/MM/YYYY)", "Cost (AED)", "Supplier", "Invoice No", "Warranty Until (DD/MM/YYYY)", "Notes"]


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
    ws.append(["", "Laptop", "Dell", "Latitude 5440", "ABC123", "", "", "", "HO", "Accounts", "good", "081", "15/03/2024", 3500, "Jumbo Electronics", "INV-1001", "15/03/2027", "Leave Asset Tag blank to auto-number"])
    ws.append(["NJ-SIM-0001", "SIM", "du", "Business 5G", "", "", "8997100000000000001", "0501234567", "HO", "", "good", "107", "01/01/2024", 0, "du", "", "", ""])
    for i, w in enumerate([14, 12, 14, 18, 16, 18, 22, 14, 10, 14, 10, 14, 20, 11, 20, 12, 22, 34], start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    ws2 = wb.create_sheet("Types")
    ws2.append(["Type (use any of these)"])
    for k, v in ASSET_TYPES.items():
        ws2.append([f"{v['label']}  ({k})"])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": 'attachment; filename="Nishka_Assets_Import_Template.xlsx"'})


def _col(h: str) -> str:
    return re.sub(r"[^a-z]", "", (h or "").lower().split("(")[0])


@router.post("/import")
async def import_xlsx(request: Request, file: UploadFile = File(...), dry_run: bool = True):
    """Bulk-load the existing register. Rows with an Assigned-To are marked assigned immediately (already in use — no
    confirmation round-trip). dry_run=true previews and validates without writing."""
    actor, caps = await _ctx(request)
    _manage_only(caps)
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
            "supplier": "supplier", "invoiceno": "invoice_no", "warrantyuntil": "warranty_until", "notes": "notes", "status": "status"}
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
        t = _norm_type(cell(r, "type"))
        if not cell(r, "type"):
            errs.append("Type missing")
        tag = str(cell(r, "tag") or "").upper()
        if tag:
            if not TAG_RX.match(tag):
                errs.append(f"Bad tag '{tag}'")
            elif tag in seen_tags or await db.it_assets.find_one({"tag": tag}, {"_id": 1}):
                errs.append(f"Tag {tag} already exists")
            seen_tags.add(tag)
        serial = str(cell(r, "serial") or "")
        if serial:
            if serial.upper() in seen_serials or await db.it_assets.find_one({"serial": {"$regex": f"^{re.escape(serial)}$", "$options": "i"}}, {"_id": 1}):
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
        doc = {"tag": tag, "type": t, "brand": str(cell(r, "brand") or ""), "model": str(cell(r, "model") or ""), "serial": serial, "imei": str(cell(r, "imei") or "").split(".")[0], "sim_number": str(cell(r, "sim_number") or "").split(".")[0],
               "phone_number": str(cell(r, "phone_number") or "").split(".")[0], "branch": branch, "location": str(cell(r, "location") or ""), "condition": cond, "status": status, "assigned_to": who,
               "purchase": {"date": pdate, "cost": _r2(cell(r, "cost")), "supplier": str(cell(r, "supplier") or ""), "invoice_no": str(cell(r, "invoice_no") or ""), "po_number": "", "pr_number": "", "warranty_until": wdate},
               "notes": str(cell(r, "notes") or "")}
        out.append({"row": n, "tag": tag or "(auto)", "type": ASSET_TYPES[t]["label"], "brand_model": f"{doc['brand']} {doc['model']}".strip(), "serial": serial, "assigned_to": (who or {}).get("name") or "", "cost": doc["purchase"]["cost"], "errors": errs})
        if not errs:
            ok_docs.append(doc)
    result = {"rows": out, "valid": len(ok_docs), "invalid": sum(1 for o in out if o["errors"]), "dry_run": dry_run, "inserted": 0}
    if dry_run or not ok_docs:
        return result
    ts = _now()
    for d in ok_docs:
        d["tag"] = d["tag"] or await next_tag(d["type"])
        d.update({"asset_id": str(uuid.uuid4()), "specs": "", "useful_life_years": None, "pending_handover": None, "ticket_id": None, "pr_id": None,
                  "assigned_at": ts if d["assigned_to"] else None, "acknowledged_at": ts if d["assigned_to"] else None, "created_at": ts, "updated_at": ts, "created_by": _who(actor),
                  "history": [_hist(actor, "imported", f"Bulk import from {file.filename}" + (f" — already in use by {d['assigned_to']['name']}" if d["assigned_to"] else ""))]})
    await db.it_assets.insert_many(ok_docs)
    result["inserted"] = len(ok_docs)
    return result


@router.get("/{asset_id}")
async def get_asset(asset_id: str, request: Request):
    actor, caps = await _ctx(request)
    a = await _get(asset_id, actor, caps)
    a = enrich(a)
    a["can_manage"] = caps["manage"]
    a["can_confirm"] = a["status"] == "pending_receipt" and ((a.get("pending_handover") or {}).get("to") or {}).get("employee_id") == str(actor.get("employee_id"))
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
           "useful_life_years": body.useful_life_years, "notes": (body.notes or "").strip(), "ticket_id": None, "pr_id": None, "created_at": ts, "updated_at": ts, "created_by": _who(actor),
           "history": [_hist(actor, "created", f"Added to the register" + (f" — already in use by {who['name']}" if who else ""))]}
    await db.it_assets.insert_one(doc)
    return enrich({k: v for k, v in doc.items() if k != "_id"})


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
           "notes": (body.notes or "").strip(), "updated_at": _now()}
    changed = [k for k in upd if k not in ("updated_at",) and upd[k] != a.get(k)]
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": upd, "$push": {"history": _hist(actor, "edited", ", ".join(changed) or "no changes")}})
    return await get_asset(asset_id, request)


async def _notify(eid: str, title: str, message: str, asset_id: str):
    try:
        await create_notification(title=title, message=message, notification_type="it_asset", recipient_employee_id=eid, reference_type="asset", reference_id=asset_id)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[assets] notification failed: {e}")


@router.post("/{asset_id}/assign")
async def assign_asset(asset_id: str, body: AssignIn, request: Request):
    """IT hands the asset to an employee → they must confirm receipt before it counts as theirs."""
    actor, caps = await _ctx(request)
    _manage_only(caps)
    a = await _get(asset_id, actor, caps)
    if a["status"] not in ("in_stock", "pending_receipt"):
        raise HTTPException(status_code=400, detail=f"Only an in-stock asset can be handed over (this one is {STATUSES.get(a['status'], a['status']).lower()})")
    who = await _employee(body.to_employee_id)
    ts = _now()
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": "pending_receipt", "pending_handover": {"to": who, "by": _who(actor), "at": ts, "note": (body.note or "").strip()}, "updated_at": ts},
                                                             "$push": {"history": _hist(actor, "handed_over", f"To {who['name']} — awaiting receipt confirmation" + (f": {body.note.strip()}" if (body.note or '').strip() else ""))}})
    await _notify(who["employee_id"], f"{ASSET_TYPES[a['type']]['label']} {a['tag']} handed to you",
                  f"{actor.get('name') or 'IT'} handed over {a.get('brand', '')} {a.get('model', '')} ({a['tag']}). Please confirm you received it in Nishka One → My Assets.", asset_id)
    if a.get("ticket_id"):
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": a["ticket_id"], "action": "asset_handed_over", "old_value": "", "new_value": a["tag"], "performed_by": str(actor.get("employee_id")),
                                             "performed_by_name": actor.get("name") or "", "details": f"{ASSET_TYPES[a['type']]['label']} {a['tag']} handed over to {who['name']} — awaiting their confirmation", "created_at": datetime.now(timezone.utc)})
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
        await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": back, "updated_at": ts}, "$push": {"history": _hist(actor, "repair_done", (body.note or "").strip())}})
    else:
        await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"status": "in_repair", "updated_at": ts}, "$push": {"history": _hist(actor, "sent_for_repair", (body.note or "").strip())}})
    return await get_asset(asset_id, request)


@router.post("/{asset_id}/retire")
async def retire_asset(asset_id: str, body: NoteIn, request: Request):
    actor, caps = await _ctx(request)
    _manage_only(caps)
    a = await _get(asset_id, actor, caps)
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
    return {"success": True}


# ─────────────────────────────── Procurement hook ───────────────────────────────
async def create_assets_from_grn(pr: dict, po: dict, grn: dict, actor: dict) -> List[dict]:
    """IT & Electronics goods received → one asset per unit lands in stock with its PR / PO / supplier / cost."""
    created = []
    for gl in grn.get("lines") or []:
        qty = int(float(gl.get("received_qty") or 0))
        if qty <= 0:
            continue
        t = detect_type(gl.get("description") or "")
        for _ in range(min(qty, 50)):
            tag = await next_tag(t)
            ts = _now()
            doc = {"asset_id": str(uuid.uuid4()), "tag": tag, "type": t, "brand": "", "model": (gl.get("description") or "")[:80], "serial": "", "imei": "", "sim_number": "", "phone_number": "", "specs": "", "condition": "new",
                   "branch": str(po.get("branch") or pr.get("branch") or "").upper(), "location": "IT store", "status": "in_stock", "assigned_to": None, "assigned_at": None, "acknowledged_at": None, "pending_handover": None,
                   "purchase": {"date": (grn.get("received_at") or ts)[:10], "cost": _r2(gl.get("unit_price")), "supplier": (po.get("supplier") or {}).get("name") or grn.get("supplier_name") or "", "invoice_no": "",
                                "po_number": po.get("number") or "", "pr_number": pr.get("number") or "", "warranty_until": None, "grn_number": grn.get("number")},
                   "useful_life_years": None, "notes": f"Received via {grn.get('number')} against {po.get('number')} for {pr.get('number')}" + (f" (Helpdesk {pr.get('ticket_number')})" if pr.get("ticket_number") else ""),
                   "ticket_id": pr.get("ticket_id"), "pr_id": pr.get("pr_id"), "created_at": ts, "updated_at": ts, "created_by": _who(actor),
                   "history": [_hist(actor, "received", f"Goods receipt {grn.get('number')} · {po.get('number')} · {(po.get('supplier') or {}).get('name') or ''}")]}
            await db.it_assets.insert_one(doc)
            created.append({"asset_id": doc["asset_id"], "tag": tag, "type": t})
    return created
