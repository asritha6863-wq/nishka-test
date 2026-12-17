from helpers.resp_cache import cached  # pt.571
from fastapi import APIRouter, HTTPException, UploadFile, File, Request
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta, timezone
import uuid
import logging

from database import db
from helpers.permissions import get_user_permissions
from helpers.notifications import create_notification
from helpers.org import get_department_head, get_branches_led_by, ACTIVE_FILTER, ticket_departments_for
import base64
import re
from pathlib import Path

router = APIRouter(prefix="/api", tags=["Tickets"])

# ==================== SUPPORT TICKETS MODULE ====================

# Default Ticket Categories (used for initial DB seeding only)
DEFAULT_TICKET_CATEGORIES = {
    "it_hardware": {
        "name": "IT & Hardware",
        "icon": "hardware-chip-outline",
        "color": "#2196F3",
        "description": "POS, Network, Printers, ERP, Software issues",
        "routes_to": "it",
        "types": [
            {"code": "ITH001", "name": "POS not starting", "priority": "critical", "sla_hours": 2},
            {"code": "ITH002", "name": "POS login/slowdown issue", "priority": "high", "sla_hours": 6},
            {"code": "ITH003", "name": "Invoice/Receipt printing error", "priority": "high", "sla_hours": 6},
            {"code": "ITH004", "name": "Barcode scanner failure", "priority": "high", "sla_hours": 6},
            {"code": "ITH005", "name": "Payment terminal/Card error", "priority": "critical", "sla_hours": 2},
            {"code": "ITH006", "name": "Printer/Scanner hardware issue", "priority": "high", "sla_hours": 6},
            {"code": "ITH007", "name": "CCTV offline", "priority": "critical", "sla_hours": 2},
            {"code": "ITH008", "name": "Network/Internet down", "priority": "critical", "sla_hours": 2},
            {"code": "ITH009", "name": "Computer/Laptop issue", "priority": "medium", "sla_hours": 24},
            {"code": "ITH010", "name": "ERP login/access issue", "priority": "high", "sla_hours": 6},
            {"code": "ITH011", "name": "Software installation/update", "priority": "low", "sla_hours": 48},
            {"code": "ITH012", "name": "Email/Communication issue", "priority": "medium", "sla_hours": 24},
            {"code": "ITH013", "name": "Password reset/Account setup", "priority": "high", "sla_hours": 6},
            {"code": "ITH999", "name": "Other IT issue (specify)", "priority": "medium", "sla_hours": 24},
            {"code": "ITH016", "name": "ERP / JewelStep data issue (stock mismatch, wrong entry)", "priority": "high", "sla_hours": 6},
            {"code": "ITH017", "name": "JewelStep payment-mode correction (wrong Cash / Card / Tabby…)", "priority": "high", "sla_hours": 6, "structured": "payment_mode"},
            {"code": "ITH018", "name": "Request new laptop / mobile / device", "priority": "medium", "sla_hours": 48, "structured": "device_request"},
            {"code": "ITH019", "name": "Customer details (KYC) data request — Marketing", "priority": "medium", "sla_hours": 48, "structured": "kyc_request"},
            {"code": "ITH020", "name": "Request new software / subscription", "priority": "medium", "sla_hours": 48, "structured": "device_request"}
        ]
    },
    "operations": {
        "name": "Store Operations",
        "icon": "storefront-outline",
        "color": "#4CAF50",
        "description": "Store daily operations, security issues",
        "routes_to": "operations",
        "types": [
            {"code": "OPS001", "name": "Display/Lighting issue", "priority": "medium", "sla_hours": 24},
            {"code": "OPS002", "name": "Security system issue", "priority": "critical", "sla_hours": 2},
            {"code": "OPS003", "name": "Safe/Vault issue", "priority": "critical", "sla_hours": 2},
            {"code": "OPS004", "name": "Biometric machine issue", "priority": "medium", "sla_hours": 24},
            {"code": "OPS005", "name": "Cleaning/Housekeeping", "priority": "low", "sla_hours": 48},
            {"code": "OPS006", "name": "Store opening/closing issue", "priority": "high", "sla_hours": 6},
            {"code": "OPS999", "name": "Other operations issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "maintenance": {
        "name": "Maintenance",
        "icon": "construct-outline",
        "color": "#795548",
        "description": "AC, Electrical, Furniture, Glass, Shutter, Alarm, Civil Defence",
        "routes_to": "maintenance",
        "types": [
            {"code": "MNT001", "name": "AC/HVAC issue", "priority": "medium", "sla_hours": 24},
            {"code": "MNT002", "name": "Electrical issue", "priority": "high", "sla_hours": 6},
            {"code": "MNT003", "name": "Furniture damage/repair", "priority": "low", "sla_hours": 48},
            {"code": "MNT004", "name": "Glass door damage", "priority": "high", "sla_hours": 6},
            {"code": "MNT005", "name": "Shutter problem", "priority": "high", "sla_hours": 6},
            {"code": "MNT006", "name": "Fire alarm issue", "priority": "critical", "sla_hours": 2},
            {"code": "MNT007", "name": "Civil defence issue", "priority": "critical", "sla_hours": 2},
            {"code": "MNT008", "name": "Plumbing issue", "priority": "medium", "sla_hours": 24},
            {"code": "MNT009", "name": "Painting/Wall repair", "priority": "low", "sla_hours": 48},
            {"code": "MNT010", "name": "Ceiling/Floor repair", "priority": "medium", "sla_hours": 24},
            {"code": "MNT011", "name": "Signage repair", "priority": "medium", "sla_hours": 24},
            {"code": "MNT999", "name": "Other maintenance issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "inventory_gold": {
        "name": "Inventory - Gold",
        "icon": "cube-outline",
        "color": "#FFB300",
        "description": "Gold stock, transfers, weight discrepancy, purity issues",
        "routes_to": "inventory",
        "types": [
            {"code": "INVG001", "name": "Gold stock correction", "priority": "high", "sla_hours": 6},
            {"code": "INVG002", "name": "Gold weight discrepancy", "priority": "critical", "sla_hours": 2},
            {"code": "INVG003", "name": "Gold transfer mismatch", "priority": "high", "sla_hours": 6},
            {"code": "INVG004", "name": "Gold purity issue", "priority": "critical", "sla_hours": 2},
            {"code": "INVG005", "name": "Gold tagging/Barcode issue", "priority": "medium", "sla_hours": 24},
            {"code": "INVG006", "name": "Gold replenishment request", "priority": "medium", "sla_hours": 24},
            {"code": "INVG999", "name": "Other gold inventory issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "inventory_diamond": {
        "name": "Inventory - Diamond",
        "icon": "diamond-outline",
        "color": "#00BCD4",
        "description": "Diamond stock, certification, grading, transfer issues",
        "routes_to": "inventory",
        "types": [
            {"code": "INVD001", "name": "Diamond stock correction", "priority": "high", "sla_hours": 6},
            {"code": "INVD002", "name": "Diamond certification issue", "priority": "critical", "sla_hours": 2},
            {"code": "INVD003", "name": "Diamond transfer mismatch", "priority": "high", "sla_hours": 6},
            {"code": "INVD004", "name": "Diamond grading discrepancy", "priority": "critical", "sla_hours": 2},
            {"code": "INVD005", "name": "Diamond tagging/Barcode issue", "priority": "medium", "sla_hours": 24},
            {"code": "INVD006", "name": "Diamond replenishment request", "priority": "medium", "sla_hours": 24},
            {"code": "INVD999", "name": "Other diamond inventory issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "inventory_general": {
        "name": "Inventory - General",
        "icon": "cube-outline",
        "color": "#FF9800",
        "description": "General stock, requirements, tagging, weighing scale issues",
        "routes_to": "inventory",
        "types": [
            {"code": "INV001", "name": "Stock correction request", "priority": "medium", "sla_hours": 24},
            {"code": "INV002", "name": "Item tagging/Barcode issue", "priority": "medium", "sla_hours": 24},
            {"code": "INV003", "name": "Transfer mismatch", "priority": "high", "sla_hours": 6},
            {"code": "INV004", "name": "Physical stock discrepancy", "priority": "high", "sla_hours": 6},
            {"code": "INV005", "name": "Item not found in system", "priority": "medium", "sla_hours": 24},
            {"code": "INV006", "name": "New item requirement", "priority": "medium", "sla_hours": 24},
            {"code": "INV007", "name": "Stock replenishment request", "priority": "medium", "sla_hours": 24},
            {"code": "INV008", "name": "Weighing scale issue", "priority": "high", "sla_hours": 6},
            {"code": "INV999", "name": "Other inventory issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "hr_admin": {
        "name": "HR & Admin",
        "icon": "people-outline",
        "color": "#E91E63",
        "description": "Leave, Salary, Documents, Training, Grievances",
        "routes_to": "hr",
        "types": [
            {"code": "HR001", "name": "Leave application issue", "priority": "medium", "sla_hours": 24},
            {"code": "HR002", "name": "Salary/Payslip query", "priority": "high", "sla_hours": 6},
            {"code": "HR003", "name": "Document request (letter/NOC)", "priority": "medium", "sla_hours": 24},
            {"code": "HR004", "name": "ID card/Access card issue", "priority": "medium", "sla_hours": 24},
            {"code": "HR005", "name": "Insurance/Medical claim", "priority": "medium", "sla_hours": 24},
            {"code": "HR006", "name": "Visa/Labor card query", "priority": "high", "sla_hours": 6},
            {"code": "HR007", "name": "Training request", "priority": "low", "sla_hours": 48},
            {"code": "HR008", "name": "Grievance/Complaint", "priority": "high", "sla_hours": 6},
            {"code": "HR009", "name": "Attendance correction", "priority": "medium", "sla_hours": 24},
            {"code": "HR999", "name": "Other HR issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "finance": {
        "name": "Finance",
        "icon": "cash-outline",
        "color": "#9C27B0",
        "description": "VAT, Invoices, Payments, Card swiping issues",
        "routes_to": "finance",
        "types": [
            {"code": "FIN001", "name": "VAT invoice correction", "priority": "high", "sla_hours": 6},
            {"code": "FIN002", "name": "Credit note request", "priority": "medium", "sla_hours": 24},
            {"code": "FIN003", "name": "Invoice editing request", "priority": "medium", "sla_hours": 24},
            {"code": "FIN004", "name": "Payment gateway issue", "priority": "critical", "sla_hours": 2},
            {"code": "FIN005", "name": "Card swiping machine error", "priority": "critical", "sla_hours": 2},
            {"code": "FIN006", "name": "Bank reconciliation error", "priority": "medium", "sla_hours": 24},
            {"code": "FIN007", "name": "Tax calculation error", "priority": "high", "sla_hours": 6},
            {"code": "FIN008", "name": "Petty cash request", "priority": "medium", "sla_hours": 24},
            {"code": "FIN999", "name": "Other finance issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "marketing": {
        "name": "Marketing",
        "icon": "megaphone-outline",
        "color": "#FF5722",
        "description": "Promotions, Standee, Flex, Creative requirements, Events",
        "routes_to": "marketing",
        "types": [
            {"code": "MKT001", "name": "Promotion/Offer setup", "priority": "high", "sla_hours": 6},
            {"code": "MKT002", "name": "Standee/Banner request", "priority": "medium", "sla_hours": 24},
            {"code": "MKT003", "name": "Flex/Signage change", "priority": "medium", "sla_hours": 24},
            {"code": "MKT004", "name": "Creative design requirement", "priority": "medium", "sla_hours": 24},
            {"code": "MKT005", "name": "Social media content request", "priority": "medium", "sla_hours": 24},
            {"code": "MKT006", "name": "Website update request", "priority": "medium", "sla_hours": 24},
            {"code": "MKT007", "name": "Event/Campaign support", "priority": "high", "sla_hours": 6},
            {"code": "MKT008", "name": "Photography/Video request", "priority": "medium", "sla_hours": 24},
            {"code": "MKT999", "name": "Other marketing request (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "investment": {
        "name": "Investment Support",
        "icon": "briefcase-outline",
        "color": "#00BCD4",
        "description": "Agreements, Legal, Documentation",
        "routes_to": "investment",
        "types": [
            {"code": "INS001", "name": "Agreement preparation", "priority": "medium", "sla_hours": 24},
            {"code": "INS002", "name": "Agreement renewal", "priority": "high", "sla_hours": 6},
            {"code": "INS003", "name": "Legal documentation", "priority": "medium", "sla_hours": 24},
            {"code": "INS004", "name": "Investor query", "priority": "high", "sla_hours": 6},
            {"code": "INS005", "name": "Scheme/Plan clarification", "priority": "medium", "sla_hours": 24},
            {"code": "INS006", "name": "Payout/Settlement query", "priority": "high", "sla_hours": 6},
            {"code": "INS999", "name": "Other investment issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "general": {
        "name": "General",
        "icon": "help-circle-outline",
        "color": "#607D8B",
        "description": "Feedback, Suggestions, Other issues",
        "routes_to": "general",
        "types": [
            {"code": "GEN001", "name": "Customer feedback/complaint", "priority": "high", "sla_hours": 6},
            {"code": "GEN002", "name": "Suggestion/Improvement idea", "priority": "low", "sla_hours": 48},
            {"code": "GEN003", "name": "Inter-department request", "priority": "medium", "sla_hours": 24},
            {"code": "GEN004", "name": "Stationery/Supplies request", "priority": "low", "sla_hours": 48},
            {"code": "GEN999", "name": "Other request (specify)", "priority": "medium", "sla_hours": 24}
        ]
    }
}

# Helper: load categories from DB, fallback to defaults
async def get_categories_from_db() -> Dict[str, Any]:
    """Load ticket categories from DB. Seeds defaults if empty."""
    categories = await db.ticket_categories.find({"is_active": {"$ne": False}}, {"_id": 0}).to_list(100)
    if categories:
        return {c["category_id"]: c for c in categories}
    # Seed defaults if DB is empty
    for cat_id, cat_data in DEFAULT_TICKET_CATEGORIES.items():
        doc = {
            "category_id": cat_id,
            **cat_data,
            "is_active": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        await db.ticket_categories.update_one({"category_id": cat_id}, {"$set": doc}, upsert=True)
    categories = await db.ticket_categories.find({"is_active": {"$ne": False}}, {"_id": 0}).to_list(100)
    return {c["category_id"]: c for c in categories}


# Priority configuration
TICKET_PRIORITIES = {
    "critical": {"label": "Critical", "color": "#EF4444", "response_hours": 0.5, "resolution_hours": 2},
    "high": {"label": "High", "color": "#F97316", "response_hours": 1, "resolution_hours": 6},
    "medium": {"label": "Medium", "color": "#EAB308", "response_hours": 4, "resolution_hours": 24},
    "low": {"label": "Low", "color": "#3B82F6", "response_hours": 8, "resolution_hours": 48}
}

# Department routing based on ticket category
TICKET_DEPARTMENT_ROUTING = {
    "it_hardware": "IT Department",
    "operations": "Operations Department",
    "maintenance": "Maintenance Department",
    "inventory_gold": "Inventory Department",
    "inventory_diamond": "Inventory Department",
    "inventory_general": "Inventory Department",
    "hr_admin": "HR Department",
    "finance": "Finance Department",
    "marketing": "Marketing Department",
    "investment": "Investment Department",
    "general": "General Support",
}

# Status configuration
TICKET_STATUSES = {
    "open": {"label": "Open", "color": "#6B7280"},
    "pending_approval": {"label": "Pending Approval", "color": "#F59E0B"},
    "approved": {"label": "Approved", "color": "#10B981"},
    "rejected": {"label": "Rejected", "color": "#EF4444"},
    "assigned": {"label": "Assigned", "color": "#3B82F6"},
    "in_progress": {"label": "In Progress", "color": "#8B5CF6"},
    "waiting_user": {"label": "Waiting on User", "color": "#F59E0B"},
    "pending_confirmation": {"label": "Awaiting Store Confirmation", "color": "#F97316"},
    "pending_procurement": {"label": "With Procurement", "color": "#0F766E"},  # pt.305 — hardware request turned into a Purchase Request
    "ready_for_collection": {"label": "Ready for collection", "color": "#0EA5E9"},  # pt.308 — asset received by IT, requester collects + confirms
    "resolved": {"label": "Resolved", "color": "#22C55E"},
    "closed": {"label": "Closed", "color": "#6B7280"},
    "escalated": {"label": "Escalated", "color": "#EF4444"}
}

# pt.308 — Repair-or-Buy: IT's call on a hardware ticket before anything reaches Procurement
HARDWARE_DECISIONS = {"repair": "Repair", "buy": "Replace (buy)", "reuse": "Reuse spare"}
# pt.333 — "Request new laptop / mobile / device": Repair-or-Buy defaults to buy so IT can send it to Procurement at once
DEVICE_REQUEST_CODE = "ITH018"
SOFTWARE_REQUEST_CODE = "ITH020"   # pt.588 — owner: software / subscription is its own request type (device flow, kind fixed to software)
DEVICE_TYPE_CODES = {DEVICE_REQUEST_CODE, SOFTWARE_REQUEST_CODE}
DEVICE_KINDS = {"laptop": "Laptop", "mobile": "Mobile phone", "sim": "SIM card", "tablet": "Tablet", "printer": "Printer", "pos": "POS / terminal",
                "software": "Software", "other": "Other device"}   # pt.558 — SIM card · pt.584 — Software (licence / subscription / app)


def device_kind_list(kinds: Optional[List[str]], kind: Optional[str] = None) -> List[str]:
    """pt.573 — the devices asked for, in the order picked, known kinds only, no repeats."""
    return list(dict.fromkeys(k for k in (str(x or "").strip().lower() for x in (kinds or [kind])) if k in DEVICE_KINDS))


def device_kinds_label(kinds: List[str]) -> str:
    return " + ".join(DEVICE_KINDS[k] for k in kinds)


def ticket_has_sim(ticket: dict) -> bool:
    return ticket.get("device_kind") == "sim" or "sim" in (ticket.get("device_kinds") or [])


DEVICE_REQUEST_TYPE = {"code": DEVICE_REQUEST_CODE, "name": "Request new laptop / mobile / device", "priority": "medium", "sla_hours": 48, "structured": "device_request"}
SOFTWARE_REQUEST_TYPE = {"code": SOFTWARE_REQUEST_CODE, "name": "Request new software / subscription", "priority": "medium", "sla_hours": 48, "structured": "device_request"}


async def ensure_device_request_type() -> None:
    """Idempotent: the device-request (pt.333) and KYC (pt.516) types live under IT & Hardware."""
    from routes.ticket_kyc_flow import KYC_TYPE
    from pymongo.errors import DuplicateKeyError
    try:   # pt.588 — once: software has its own type now → the device type's name drops its "/ SOFTWARE" ending (owner renamed it on live)
        await db.boot_fixes.insert_one({"_id": "pt588_ith018_name", "at": datetime.now(timezone.utc).isoformat()})
        cat = await db.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0, "types": 1}) or {}
        for t in cat.get("types") or []:
            if t.get("code") == DEVICE_REQUEST_CODE and re.search(r"\s*/\s*SOFTWARE\s*$", t.get("name") or "", re.I):
                await db.ticket_categories.update_one({"category_id": "it_hardware", "types.code": DEVICE_REQUEST_CODE},
                                                      {"$set": {"types.$.name": re.sub(r"\s*/\s*SOFTWARE\s*$", "", t["name"], flags=re.I)}})
    except DuplicateKeyError:
        pass
    for typ in (DEVICE_REQUEST_TYPE, KYC_TYPE, SOFTWARE_REQUEST_TYPE):
        cat = await db.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0, "types.code": 1})
        if cat and typ["code"] not in {t.get("code") for t in (cat.get("types") or [])}:
            await db.ticket_categories.update_one({"category_id": "it_hardware"}, {"$push": {"types": typ}, "$set": {"updated_at": datetime.now(timezone.utc).isoformat()}})


# pt.516 — "for whom" is compulsory on these types (mistakes · cash/card corrections · laptop / system needs); mistakes feed the report
FOR_WHOM_REQUIRED_CODES = {"ITH014", "ITH015", "ITH016", "ITH017", "ITH018", "ITH020", "FIN001", "FIN003", "FIN005"}
MISTAKE_CODES = {"ITH016", "ITH017", "FIN001", "FIN003", "FIN005"}   # pt.605 — + Finance card swiping machine error (Finance → Cash / card difference already opens ITH017)
CASH_CARD_CODES = {"ITH017", "FIN005"}   # pt.605 — one wrong Cash / Card entry raised under IT and under Finance counts once


def type_flags(t: dict) -> dict:
    """{for_whom_required, mistake} — a type's own flag wins over the defaults above."""
    code = t.get("code")
    fw, mk = t.get("for_whom_required"), t.get("mistake")
    return {"for_whom_required": bool(code in FOR_WHOM_REQUIRED_CODES if fw is None else fw), "mistake": bool(code in MISTAKE_CODES if mk is None else mk)}


def _with_flags(categories: Dict[str, Any]) -> Dict[str, Any]:
    for c in categories.values():
        c["types"] = [{**t, **type_flags(t)} for t in c.get("types") or []]
    return categories


async def resolve_for_employee(raw: Optional[dict], fallback_id: str = "") -> Optional[dict]:
    """pt.333 — {employee_id} → {employee_id, name, designation, store_id} from the HR record; None when blank / unknown."""
    eid = str((raw or {}).get("employee_id") or "").strip() or fallback_id
    if not eid:
        return None
    u = await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "department": 1})
    if not u:
        raise HTTPException(status_code=400, detail=f"Employee {eid} was not found — pick the person from the list")
    return {"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "designation": u.get("designation") or "", "store_id": str(u.get("branch_id") or "").upper(), "department": u.get("department") or ""}

# Pydantic models for tickets
class TicketCreate(BaseModel):
    title: str
    description: str
    category: str
    type_code: str
    priority: Optional[str] = None  # Will be auto-set from type if not provided
    store_id: str
    device_id: Optional[str] = None
    device_name: Optional[str] = None
    attachments: Optional[List[dict]] = []
    emergency: Optional[bool] = False   # pt.324 — managers/directors only: resolve within 1 day, faster escalation
    payment_correction: Optional[dict] = None  # pt.329 — ITH017 structured form {invoice_no, invoice_date, amount, wrong_mode, correct_mode, reason}
    for_employee: Optional[dict] = None   # pt.333 — {employee_id} the ticket / device is for (defaults to the creator)
    device_kind: Optional[str] = None     # pt.333 — ITH018: laptop | mobile | sim | tablet | printer | pos | other
    device_kinds: Optional[List[str]] = None   # pt.573 — several devices on ONE ticket (e.g. mobile + SIM)
    sim_details: Optional[dict] = None    # pt.559 — ITH018 + sim: {form, network, number_mode, number, plan, data_gb, cost_limit}
    kyc_request: Optional[dict] = None    # pt.516 — ITH019 {purpose, fields[], stores[], date_from, date_to, needed_by}
    is_test: Optional[bool] = False       # pt.586 — SuperAdmin / 007: TEST-yyyy-nnnnn, kept out of every report / dashboard

class TicketUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    assigned_to: Optional[str] = None
    resolution_notes: Optional[str] = None
    root_cause: Optional[str] = None

class TicketComment(BaseModel):
    comment: str
    is_internal: bool = False
    attachments: Optional[List[dict]] = []

# Generate unique ticket number
async def generate_ticket_number():
    """pt.316 — monotonic counter per year (`ticket_counters`), seeded from the highest existing number, never from a
    document count. pt.585 — a number freed by the SuperAdmin's Delete (`ticket_number_pool`) is reused first, so the series has no gaps."""
    year = datetime.now(timezone.utc).year
    key = f"TKT-{year}"
    from routes.ticket_delete import take_free_number
    freed = await take_free_number(key)
    if freed:
        return freed
    if not await db.ticket_counters.find_one({"key": key}, {"_id": 1}):
        top = 0
        async for t in db.tickets.find({"ticket_id": {"$regex": f"^{key}-\\d+$"}}, {"_id": 0, "ticket_id": 1}):
            try:
                top = max(top, int(t["ticket_id"].rsplit("-", 1)[1]))
            except ValueError:
                pass
        await db.ticket_counters.update_one({"key": key}, {"$setOnInsert": {"key": key, "seq": top}}, upsert=True)
    for _ in range(50):
        doc = await db.ticket_counters.find_one_and_update({"key": key}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
        number = f"{key}-{str(int(doc['seq'])).zfill(5)}"
        if not await db.tickets.find_one({"ticket_id": number}, {"_id": 1}):
            return number
    raise HTTPException(status_code=500, detail="Could not allocate a ticket number")

@router.get("/ticket-categories")
async def get_ticket_categories():
    """Get all ticket categories with their types from database (pt.516 — each type carries for_whom_required / mistake)"""
    return _with_flags(await get_categories_from_db())

@router.get("/ticket-types")
async def get_ticket_types(category: Optional[str] = None):
    """Get ticket types, optionally filtered by category"""
    categories = _with_flags(await get_categories_from_db())
    if category and category in categories:
        return categories[category]["types"]
    
    # Return all types flattened
    all_types = []
    for cat_key, cat_data in categories.items():
        for t in cat_data.get("types", []):
            all_types.append({**t, "category": cat_key, "category_name": cat_data["name"]})
    return all_types

@router.get("/ticket-priorities")
async def get_ticket_priorities():
    """Get priority levels"""
    return TICKET_PRIORITIES

@router.get("/ticket-statuses")
async def get_ticket_statuses():
    """Get all possible statuses"""
    return TICKET_STATUSES


# ==================== TICKET CATEGORY MANAGEMENT ====================

class TicketTypeItem(BaseModel):
    code: str
    name: str
    priority: str = "medium"
    sla_hours: int = 24
    handler_id: Optional[str] = None   # pt.638 — 'Goes to' / 'Backup' of the line: None = leave as it is, '' = nobody
    backup_id: Optional[str] = None
    backup_hours: Optional[float] = None   # pt.639 — the backup gets it after this many hours: None = leave as it is, 0 = the line's SLA hours

class TicketCategoryCreate(BaseModel):
    category_id: str
    name: str
    icon: str = "help-circle-outline"
    color: str = "#607D8B"
    description: str = ""
    routes_to: str = "general"
    types: List[TicketTypeItem] = []

async def _desk_admin(request: Optional[Request], page: str) -> None:
    """pt.638 — categories, their issue type persons and the routing levels decide who gets a ticket: HR / admins, or whoever holds that admin-portal page."""
    if request is not None:
        from helpers.session_auth import require_admin
        await require_admin(request, page)


class TicketCategoryUpdate(BaseModel):
    name: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    description: Optional[str] = None
    routes_to: Optional[str] = None
    types: Optional[List[TicketTypeItem]] = None
    is_active: Optional[bool] = None

@router.post("/ticket-categories")
async def create_ticket_category(category: TicketCategoryCreate, request: Request = None):
    """Create a new ticket category (pt.584 — the ID is letters, digits and _ only: a '/' broke Edit / Delete)"""
    await _desk_admin(request, "ticket-categories-mgmt")
    category.category_id = re.sub(r"[^a-z0-9_]+", "_", category.category_id.strip().lower()).strip("_")
    if not category.category_id:
        raise HTTPException(status_code=400, detail="Category ID must contain letters or digits (e.g. sim_cards)")
    existing = await db.ticket_categories.find_one({"category_id": category.category_id})
    if existing:
        raise HTTPException(status_code=400, detail=f"Category '{category.category_id}' already exists")
    from routes.ticket_type_route import with_people
    
    doc = {
        "category_id": category.category_id,
        "name": category.name,
        "icon": category.icon,
        "color": category.color,
        "description": category.description,
        "routes_to": category.routes_to,
        "types": await with_people([t.dict() for t in category.types], []),
        "is_active": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.ticket_categories.insert_one(doc)
    doc.pop("_id", None)
    return {"success": True, "message": f"Category '{category.name}' created", "category": doc}

@router.put("/ticket-categories/{category_id:path}")   # pt.584 — :path also reaches old IDs with a '/' (e.g. new_sim_card/e_sim)
async def update_ticket_category(category_id: str, update: TicketCategoryUpdate, request: Request = None):
    """Update an existing ticket category"""
    await _desk_admin(request, "ticket-categories-mgmt")
    existing = await db.ticket_categories.find_one({"category_id": category_id})
    if not existing:
        raise HTTPException(status_code=404, detail=f"Category '{category_id}' not found")
    
    update_fields = {"updated_at": datetime.now(timezone.utc).isoformat()}
    if update.name is not None:
        update_fields["name"] = update.name
    if update.icon is not None:
        update_fields["icon"] = update.icon
    if update.color is not None:
        update_fields["color"] = update.color
    if update.description is not None:
        update_fields["description"] = update.description
    if update.routes_to is not None:
        update_fields["routes_to"] = update.routes_to
    if update.types is not None:
        from routes.ticket_type_route import with_people   # pt.638 — a line keeps its own flags and persons unless the editor sends them
        update_fields["types"] = await with_people([t.dict() for t in update.types], existing.get("types"))
    if update.is_active is not None:
        update_fields["is_active"] = update.is_active
    
    await db.ticket_categories.update_one({"category_id": category_id}, {"$set": update_fields})
    return {"success": True, "message": f"Category '{category_id}' updated"}

@router.delete("/ticket-categories/{category_id:path}")
async def delete_ticket_category(category_id: str, request: Request = None):
    """Soft-delete a ticket category (set is_active=False)"""
    await _desk_admin(request, "ticket-categories-mgmt")
    existing = await db.ticket_categories.find_one({"category_id": category_id})
    if not existing:
        raise HTTPException(status_code=404, detail=f"Category '{category_id}' not found")
    
    # Check if tickets exist with this category
    ticket_count = await db.tickets.count_documents({"category": category_id})
    if ticket_count > 0:
        # Soft delete - just deactivate
        await db.ticket_categories.update_one(
            {"category_id": category_id},
            {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        return {"success": True, "message": f"Category deactivated ({ticket_count} existing tickets preserved)"}
    else:
        await db.ticket_categories.delete_one({"category_id": category_id})
        return {"success": True, "message": f"Category '{category_id}' deleted"}

@router.get("/ticket-categories-all")
async def get_all_ticket_categories():
    """Get ALL ticket categories including inactive (for admin)"""
    categories = await db.ticket_categories.find({}, {"_id": 0}).to_list(100)
    if not categories:
        # Seed defaults if empty
        await get_categories_from_db()
        categories = await db.ticket_categories.find({}, {"_id": 0}).to_list(100)
    counts = {r["_id"]: r["n"] async for r in db.tickets.aggregate([{"$group": {"_id": "$category", "n": {"$sum": 1}}}])}   # pt.584 — Delete vs Deactivate
    for c in categories:
        c["ticket_count"] = counts.get(c["category_id"], 0)
    return categories



# ==================== TICKET ROUTING SETTINGS ====================

class EscalationLevel(BaseModel):
    employee_id: str
    employee_name: str = ""
    escalate_after_days: int = 0  # 0 means immediate assignment

class EmergencyDays(BaseModel):
    level_2_days: int = 1   # pt.324 — Emergency tickets: Level 2 informed after N days, Level 3 after M days
    level_3_days: int = 2

class TicketRoutingConfig(BaseModel):
    category: str
    level_1: Optional[EscalationLevel] = None
    level_2: Optional[EscalationLevel] = None
    level_3: Optional[EscalationLevel] = None
    emergency: Optional[EmergencyDays] = None
    level_1_more: Optional[List[str]] = None   # pt.639 — more Level 1 people (employee IDs) who share the new tickets; None = leave as it is
    share_by: Optional[str] = None             # 'fewest' (fewest open tickets) | 'turns' (one after another); None = leave as it is

@router.get("/ticket-routing-settings")
async def get_ticket_routing_settings():
    """Get all ticket routing/escalation settings per category"""
    settings = await db.ticket_routing_settings.find({}, {"_id": 0}).to_list(100)
    # Return keyed by category for easy lookup
    result = {}
    for s in settings:
        result[s["category"]] = s
    return result

@router.put("/ticket-routing-settings/{category}")
async def update_ticket_routing(category: str, config: TicketRoutingConfig, request: Request = None):
    """Set routing/escalation levels for a ticket category"""
    await _desk_admin(request, "ticket-routing")
    categories = await get_categories_from_db()
    if category not in categories:
        raise HTTPException(status_code=400, detail=f"Invalid category: {category}")
    
    doc = {"category": category, "updated_at": datetime.now(timezone.utc).isoformat()}
    
    for level_key in ["level_1", "level_2", "level_3"]:
        level = getattr(config, level_key)
        if level and level.employee_id:
            user = await db.users.find_one({"employee_id": level.employee_id}, {"_id": 0, "name": 1})
            doc[level_key] = {
                "employee_id": level.employee_id,
                "employee_name": user.get("name", "") if user else "",
                "escalate_after_days": level.escalate_after_days
            }
        else:
            doc[level_key] = None
    em = config.emergency or EmergencyDays()
    doc["emergency"] = {"level_2_days": max(1, min(int(em.level_2_days or 1), 30)), "level_3_days": max(1, min(int(em.level_3_days or 2), 60))}
    from routes.ticket_type_route import MORE_MAX, SHARE, _active   # pt.639 — several Level 1 people share the new tickets
    if config.level_1_more is not None:
        ids = list(dict.fromkeys(str(x).strip() for x in config.level_1_more if str(x or "").strip()))
        first_id = (doc.get("level_1") or {}).get("employee_id")
        if ids and not first_id:
            raise HTTPException(status_code=400, detail="Pick the first Level 1 person before adding more")
        if first_id in ids:
            raise HTTPException(status_code=400, detail="The same person is entered twice in Level 1")
        if len(ids) > MORE_MAX:
            raise HTTPException(status_code=400, detail=f"At most {MORE_MAX + 1} people can share Level 1")
        more = []
        for eid in ids:
            u = await _active(eid)
            if not u:
                raise HTTPException(status_code=400, detail=f"Level 1: employee {eid} is not on the active staff list")
            more.append({"employee_id": u["employee_id"], "employee_name": u.get("name") or u["employee_id"]})
        doc["level_1_more"] = more
    if config.share_by is not None:
        if config.share_by not in SHARE:
            raise HTTPException(status_code=400, detail="Share the tickets by 'fewest' (fewest open tickets) or 'turns' (one after another)")
        doc["share_by"] = config.share_by
    
    await db.ticket_routing_settings.update_one(
        {"category": category}, {"$set": doc}, upsert=True
    )
    return {"success": True, "message": f"Routing settings saved for {category}"}

@router.get("/ticket-routing-settings/{category}")
async def get_single_routing(category: str):
    """Get routing settings for a single category"""
    setting = await db.ticket_routing_settings.find_one({"category": category}, {"_id": 0})
    return setting or {"category": category, "level_1": None, "level_2": None, "level_3": None}


# ==================== TICKET VISIBILITY SETTINGS ====================

@router.get("/ticket-visibility-settings")
async def get_ticket_visibility_settings():
    """Get all ticket visibility rules (role-based + employee-specific overrides).
    Employee overrides are enriched with the employee's current name/branch so the
    admin table never shows empty Name/Branch columns."""
    settings = await db.ticket_visibility_settings.find({}, {"_id": 0}).to_list(100)
    emp_ids = [s["employee_id"] for s in settings if s.get("employee_id")]
    users = {}
    if emp_ids:
        async for u in db.users.find(
            {"employee_id": {"$in": emp_ids}},
            {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "role": 1},
        ):
            users[u["employee_id"]] = u
    for s in settings:
        if s.get("employee_id"):
            u = users.get(s["employee_id"], {})
            s["employee_name"] = s.get("employee_name") or u.get("name", "")
            s["branch_id"] = s.get("branch_id") or u.get("branch_id", "")
            s["role"] = s.get("role") or u.get("role", "")
    return settings


@router.put("/ticket-visibility-settings")
async def upsert_ticket_visibility(data: dict):
    """Create or update a ticket visibility rule.
    Body: { employee_id?: str, role?: str, visibility_level: 'all'|'branch'|'own' }
    - If employee_id is provided: creates an employee-specific override
    - If role is provided: creates a role-based default
    """
    visibility_level = data.get("visibility_level")
    if visibility_level not in ("all", "branch", "own"):
        raise HTTPException(status_code=400, detail="visibility_level must be 'all', 'branch', or 'own'")

    employee_id = data.get("employee_id")
    role = data.get("role")

    if not employee_id and not role:
        raise HTTPException(status_code=400, detail="Either employee_id or role is required")

    doc = {"visibility_level": visibility_level, "updated_at": datetime.now(timezone.utc).isoformat()}

    if employee_id:
        # Employee-specific override
        user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "role": 1, "branch_id": 1})
        if not user:
            raise HTTPException(status_code=404, detail=f"Employee {employee_id} not found")
        doc["employee_id"] = employee_id
        doc["employee_name"] = user.get("name", "")
        doc["role"] = user.get("role", "")
        doc["branch_id"] = user.get("branch_id", "")
        await db.ticket_visibility_settings.update_one(
            {"employee_id": employee_id}, {"$set": doc}, upsert=True
        )
    else:
        # Role-based default
        doc["role"] = role
        await db.ticket_visibility_settings.update_one(
            {"role": role, "employee_id": {"$exists": False}}, {"$set": doc}, upsert=True
        )

    return {"success": True, "message": "Visibility setting saved"}


@router.delete("/ticket-visibility-settings/{identifier}")
async def delete_ticket_visibility(identifier: str):
    """Delete a visibility rule by employee_id or role"""
    result = await db.ticket_visibility_settings.delete_one({"employee_id": identifier})
    if result.deleted_count == 0:
        result = await db.ticket_visibility_settings.delete_one({"role": identifier, "employee_id": {"$exists": False}})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Setting not found")
    return {"success": True, "message": "Visibility setting deleted"}

# ==================== IMAGE COMPRESSION ====================

def compress_image_base64(base64_data: str, quality: int = 60) -> str:
    """Compress a base64 image to medium quality"""
    try:
        from PIL import Image
        import io
        
        # Remove data:image prefix if present
        if "," in base64_data:
            header, data = base64_data.split(",", 1)
        else:
            header, data = "", base64_data
        
        img_bytes = base64.b64decode(data)
        img = Image.open(io.BytesIO(img_bytes))
        
        # Convert to RGB if needed
        if img.mode in ('RGBA', 'P'):
            img = img.convert('RGB')
        
        # Resize if too large (max 1200px width)
        max_width = 1200
        if img.width > max_width:
            ratio = max_width / img.width
            new_size = (max_width, int(img.height * ratio))
            img = img.resize(new_size, Image.LANCZOS)
        
        # Compress to JPEG at medium quality
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=quality, optimize=True)
        compressed = base64.b64encode(buffer.getvalue()).decode()
        
        return f"data:image/jpeg;base64,{compressed}" if header else compressed
    except Exception as e:
        logging.warning(f"Image compression failed: {e}")
        return base64_data  # Return original if compression fails


@router.post("/tickets")
async def create_ticket(ticket: TicketCreate, created_by: str = "", request: Request = None):
    """Create a new support ticket with auto-assignment and image compression"""
    return await _create_or_plan(ticket, _session_id(request, created_by))


async def _create_or_plan(ticket: TicketCreate, created_by: str, plan_only: bool = False):
    """pt.588 — plan_only: every check + the route / approver / store flow, no number, nothing saved or sent (used by Edit ticket)."""
    if not created_by:
        raise HTTPException(status_code=400, detail="created_by is required")
    
    # Get creator info
    creator = await db.users.find_one({"employee_id": created_by}, {"_id": 0})
    if not creator:
        raise HTTPException(status_code=404, detail="Creator not found")
    if ticket.category == "finance" and PM_WORDS.search(f"{ticket.title} {ticket.description}"):  # pt.539 — cash / card differences belong to IT's payment-mode form
        raise HTTPException(status_code=400, detail="Cash / card (payment-mode) differences are not raised under Finance. Choose Finance → 'Cash / card difference (wrong payment mode)' or IT & Hardware → 'JewelStep payment-mode correction' — it goes to IT and Finance is kept informed.")
    
    # Get store info
    store = await db.branches.find_one({"branch_id": ticket.store_id}, {"_id": 0})
    store_name = store.get("name", ticket.store_id) if store else ticket.store_id
    
    # Get type info from DB categories
    categories = await get_categories_from_db()
    type_info = None
    for cat_key, cat_data in categories.items():
        for t in cat_data.get("types", []):
            if t["code"] == ticket.type_code:
                type_info = t
                break
        if type_info:
            break
    
    if not type_info:
        raise HTTPException(status_code=400, detail="Invalid ticket type code")
    
    # Set priority from type if not provided
    priority = ticket.priority or type_info.get("priority", "medium")
    sla_hours = type_info.get("sla_hours", TICKET_PRIORITIES[priority]["resolution_hours"])
    # pt.324 — Emergency (managers/directors only): resolve within 1 day, escalates on the emergency day counts
    from routes.ticket_escalation import EMERGENCY_ROLES, EMERGENCY_HOURS, notify_assigned, notify_approver
    emergency = bool(ticket.emergency)
    if emergency and (creator.get("role") or "employee").lower() not in EMERGENCY_ROLES:
        raise HTTPException(status_code=403, detail="Only managers and directors can mark a ticket as Emergency")
    if emergency:
        sla_hours = min(sla_hours, EMERGENCY_HOURS)
        if priority in ("medium", "low"):
            priority = "high"
    
    now = datetime.now(timezone.utc)
    
    # Get department routing based on category
    routed_department = TICKET_DEPARTMENT_ROUTING.get(ticket.category, "General Support")
    
    # Compress attached images to medium quality
    compressed_attachments = []
    for att in (ticket.attachments or []):
        if att.get("base64") and att.get("type", "").startswith("image"):
            att["base64"] = compress_image_base64(att["base64"], quality=60)
        compressed_attachments.append(att)
    
    # Check routing settings for auto-assignment
    routing = await db.ticket_routing_settings.find_one({"category": ticket.category}, {"_id": 0})
    assigned_to = None
    assigned_to_name = None
    type_route = None   # pt.638 — the issue type's own person / backup, kept on the ticket
    why_first = None    # pt.639 — why this person (shared between the Level 1 people / covering for someone on leave)
    initial_status = "pending_approval"
    pending_approval_by = None
    pending_approval_by_name = None
    approval_route = None   # pt.587 — why this approver (shown on the ticket)
    
    creator_role = creator.get("role", "employee")
    creator_branch = creator.get("branch_id", "")
    
    # Determine if approval is needed based on creator's role/location
    needs_approval = False
    
    if creator_role in ["manager", "director", "hod", "coo", "md", "chairman", "superadmin", "hr"]:
        # Senior roles skip approval — go directly to configured assignee
        needs_approval = False
    elif creator_branch and creator_branch != "HO":
        # Store staff — need manager/director approval first
        branch_info = await db.branches.find_one({"branch_id": creator_branch}, {"_id": 0})
        if branch_info:
            approver_id = branch_info.get("manager_id") or branch_info.get("director_id")
            if approver_id:
                approver = await db.users.find_one({"employee_id": approver_id}, {"_id": 0})
                if approver:
                    pending_approval_by = approver_id
                    pending_approval_by_name = approver.get("name", approver_id)
                    needs_approval = True
    else:
        # pt.587 — HO staff: the employee's own Reporting Hierarchy first (Manager, then HOD in Employee Management);
        # only when both are blank → the department head (Departments master, else the senior-most member of the department)
        ho_dept = creator.get("department", "")
        for fld, why in (("manager_id", "Manager in Employee Management"), ("hod_id", "HOD in Employee Management")):
            own = str(creator.get(fld) or "").strip()
            if needs_approval or not own or own == created_by:
                continue
            boss = await db.users.find_one({"employee_id": own, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1})
            if boss:
                pending_approval_by, pending_approval_by_name, needs_approval = own, boss.get("name", own), True
                approval_route = why
        if ho_dept and not needs_approval:
            configured_hod_id = await get_department_head(ho_dept)
            if configured_hod_id and configured_hod_id != created_by:
                hod = await db.users.find_one({"employee_id": configured_hod_id}, {"_id": 0})
                if hod:
                    pending_approval_by = configured_hod_id
                    pending_approval_by_name = hod.get("name", "")
                    needs_approval = True
                    approval_route = f"Head of {ho_dept}" + ("" if await get_department_head(ho_dept, auto_infer=False) else " (no HOD set on the Departments master — senior-most member)")

            if not needs_approval:
                # Fallback: find manager/director in same department at HO
                hod = await db.users.find_one({
                    "branch_id": "HO",
                    "department": ho_dept,
                    "role": {"$in": ["hod", "director", "manager"]},
                    "employee_id": {"$ne": created_by},
                    "is_active": {"$ne": False}
                }, {"_id": 0})
                if hod:
                    pending_approval_by = hod.get("employee_id")
                    pending_approval_by_name = hod.get("name", "")
                    needs_approval = True
                    approval_route = f"Senior member of {ho_dept}"
    
    # pt.329 — payment-mode corrections: structured form, approval ALWAYS required (Store Head same-day / Director otherwise), fixed IT owner
    pm_details = None
    if ticket.type_code == "ITH017":
        from routes.ticket_payment import PaymentCorrectionIn, prepare, pm_title, pm_description
        if not ticket.payment_correction:
            raise HTTPException(status_code=400, detail="Payment-mode corrections need the invoice number, date, amount and the wrong → correct payment mode")
        try:
            pm_in = PaymentCorrectionIn(**ticket.payment_correction)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"Payment-mode correction form is incomplete: {e}")
        pm_details = await prepare(pm_in, creator, ticket.store_id)
        needs_approval = True
        pending_approval_by, pending_approval_by_name = pm_details["approver"]["employee_id"], pm_details["approver"]["name"]
        if len((ticket.title or "").strip()) < 4:
            ticket.title = pm_title(pm_details)
        if len((ticket.description or "").strip()) < 4:
            ticket.description = pm_description(pm_details, creator.get("name", created_by))
    # pt.516 — mistakes / cash-card corrections / laptop & system needs: the creator (even a manager / director) must pick the staff member
    if type_flags(type_info)["for_whom_required"] and not str((ticket.for_employee or {}).get("employee_id") or "").strip():
        raise HTTPException(status_code=400, detail=f"Pick the staff member this ticket is for — “{type_info['name']}” cannot be raised without choosing who it concerns")
    # pt.333 — who the ticket is for + device request defaults
    for_employee = await resolve_for_employee(ticket.for_employee)
    device_kind, device_kinds, hardware_decision, sim_details = None, None, None, None
    if ticket.type_code in DEVICE_TYPE_CODES:
        device_kinds = ["software"] if ticket.type_code == SOFTWARE_REQUEST_CODE else device_kind_list(ticket.device_kinds, ticket.device_kind)
        if not device_kinds:
            raise HTTPException(status_code=400, detail="Pick the device type — laptop, mobile, SIM card, tablet, printer, POS, software or other")
        device_kind = next((k for k in device_kinds if k != "sim"), "sim")   # the main device (spares / asset type); the SIM steps follow `device_kinds`
        if "sim" in device_kinds:   # pt.559 / pt.560 — what it is for + suggestions, all optional (IT picks network + package)
            from helpers import sim_request
            try:
                sim_details = sim_request.clean(ticket.sim_details)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
        who = for_employee["name"] if for_employee else creator.get("name", created_by)
        noun = " + ".join(DEVICE_KINDS[k] if k == "sim" else DEVICE_KINDS[k].lower() for k in device_kinds)   # 'SIM card' keeps its capitals
        own_title = "" if len((ticket.title or "").strip()) < 4 or ticket.title.strip() == type_info["name"] else ticket.title.strip()
        if not own_title:
            ticket.title = f"New {noun} for {who}"
        if len((ticket.description or "").strip()) < 4:
            asked = own_title if own_title and "other" in device_kinds else f"{'new' if device_kinds == ['software'] else 'a new'} {noun}"   # pt.588 — never "a new other device"
            ticket.description = f"Request for {asked} for {who}" + (f" ({for_employee['designation']})" if for_employee and for_employee.get("designation") else "") + "."
        if sim_details and sim_details.get("text"):
            ticket.description = f"{ticket.description.rstrip()}\nSIM: {sim_details['text']}"
        if not ticket.device_name:
            ticket.device_name = device_kinds_label(device_kinds)
        buy_note = "New software request — buy the licence / subscription by default" if device_kinds == ["software"] else "New device request — buy by default (IT may change to Reuse spare)"
        hardware_decision = {"decision": "buy", "label": HARDWARE_DECISIONS["buy"], "note": buy_note, "by": "system", "by_name": "Nishka One", "at": now}
    # pt.506 — store IT / Finance tickets: staff → store manager → store director → department (director's own: straight through)
    from routes.ticket_store_flow import plan as store_flow_plan, on_arrival
    from routes.ticket_kyc_flow import KYC_CODE, kyc_plan, kyc_text
    from helpers.branch_scope import normalize_branch
    if ticket.type_code == KYC_CODE:  # pt.516 — Marketing → Kirti → Nithin → 007 → IT (Mansoor)
        store_flow = await kyc_plan(creator)
        ticket.title, ticket.description, kyc_details = kyc_text(ticket.kyc_request, creator)
    else:
        kyc_details = None
        store_flow = await store_flow_plan(creator, ticket.store_id, ticket.category)
    if store_flow is not None and store_flow.get("kind") == "kyc":
        needs_approval = bool(store_flow["steps"])
        pending_approval_by, pending_approval_by_name = (store_flow["steps"][0]["employee_id"], store_flow["steps"][0]["name"]) if needs_approval else (None, None)
    elif store_flow is not None:
        if for_employee and normalize_branch(for_employee.get("store_id") or "") != normalize_branch(ticket.store_id or ""):
            raise HTTPException(status_code=400, detail=f"Pick a staff member of {store_name} — {for_employee['name']} works at {for_employee.get('store_id') or 'another store'}")
        needs_approval = bool(store_flow["steps"])
        pending_approval_by, pending_approval_by_name = (store_flow["steps"][0]["employee_id"], store_flow["steps"][0]["name"]) if needs_approval else (None, None)
        if pm_details and needs_approval:
            last = store_flow["steps"][-1]
            pm_details["approver"] = {"employee_id": last["employee_id"], "name": last["name"], "role_label": last["label"]}
            pm_details["approval_rule"] = " → ".join(f"{s['label']} ({s['name'].split()[0].title()})" for s in store_flow["steps"]) + " approve"
        elif pm_details:
            pm_details["approver"] = {"employee_id": created_by, "name": creator.get("name", created_by), "role_label": "Store director"}
            pm_details["approval_rule"] = "Raised by the store director — no approval needed"
    # Service Desk — incidents skip the manager / HOD approval; payment corrections, KYC and the store chains keep theirs
    from routes.service_desk import kind_of as _sd_kind, response_hours as _sd_response_hours
    ticket_kind = _sd_kind(type_info)
    support_group = None
    if ticket_kind == "incident" and needs_approval and not pm_details and store_flow is None:
        needs_approval, pending_approval_by, pending_approval_by_name, approval_route = False, None, None, None
    if needs_approval:
        # Ticket needs approval before going to assignee
        initial_status = "pending_approval"
        assigned_to = None
        assigned_to_name = None
    else:
        # No approval needed — the issue type's own person (pt.638), else the support group's next member, else routing Level 1
        from routes.ticket_type_route import first_person
        first = await first_person(type_info, routing, emergency, commit=not plan_only, category=ticket.category)
        if first["employee_id"]:
            assigned_to, assigned_to_name, type_route, initial_status = first["employee_id"], first["name"], first["route"], "assigned"
            why_first = first.get("note")
            support_group = first.get("group")
        else:
            initial_status = "open"
        if pm_details and (pm_details.get("owner") or {}).get("employee_id"):  # pt.506 — director's own payment correction → fixed owner
            assigned_to, assigned_to_name, initial_status, type_route, why_first = pm_details["owner"]["employee_id"], pm_details["owner"].get("name") or "", "assigned", None, None
            pm_details["approved_at"], pm_details["approved_by"] = now.isoformat(), created_by
    
    from routes.ticket_delete import can_delete as _full_access, generate_test_number
    is_test = bool(ticket.is_test) and _full_access(creator)   # pt.586 — only the SuperAdmin / 007 raise test tickets
    if is_test and not ticket.title.startswith("[TEST]"):
        ticket.title = f"[TEST] {ticket.title}"   # every WhatsApp / e-mail / bell carries the title → marked [TEST]
    ticket_number = None if plan_only else await generate_test_number() if is_test else await generate_ticket_number()  # pt.506 — only after every check passed (a 400 must not burn a number)
    ticket_doc = {
        "ticket_id": ticket_number,
        "ticket_number": ticket_number,
        "title": ticket.title,
        "description": ticket.description,
        "category": ticket.category,
        "type_code": ticket.type_code,
        "type_name": type_info["name"],
        "priority": priority,
        "status": initial_status,
        
        # Department Routing
        "routed_to_department": routed_department,
        "department": routed_department,
        
        # Location
        "store_id": ticket.store_id,
        "store_name": store_name,
        
        # Device
        "device_id": ticket.device_id,
        "device_name": ticket.device_name,
        # pt.333 — for whom + device request
        "for_employee": for_employee,
        "device_kind": device_kind,
        "device_kinds": device_kinds,
        "device_kind_label": device_kinds_label(device_kinds) if device_kinds else None,
        "sim_details": sim_details,
        "hardware_decision": hardware_decision,
        "kyc_request": kyc_details,
        "mistake": type_flags(type_info)["mistake"],
        
        # People
        "created_by": created_by,
        "created_by_name": creator.get("name", created_by),
        "pending_approval_by": pending_approval_by,
        "approval_route": approval_route if pending_approval_by and store_flow is None else None,
        **({"is_test": True} if is_test else {}),
        "pending_approval_by_name": pending_approval_by_name,
        "approved_by": None,
        "approved_by_name": None,
        "approved_at": None,
        "assigned_to": assigned_to,
        "assigned_to_name": assigned_to_name,
        "assigned_by": "system" if assigned_to else None,
        "assigned_at": now if assigned_to else None,
        "type_route": type_route,
        "kind": ticket_kind,
        "support_group": support_group,
        
        # Escalation tracking
        "escalation_level": 1 if assigned_to else 0,
        "escalation_history": [{"level": 1, "employee_id": assigned_to, "employee_name": assigned_to_name, "assigned_at": now.isoformat(), **({"reason": why_first} if why_first else {})}] if assigned_to else [],
        
        # SLA
        "sla_response_due": now + timedelta(hours=await _sd_response_hours(priority)),   # Service Desk — set per priority in the setup screen
        "sla_resolution_due": now + timedelta(hours=sla_hours),
        "sla_breached": False,
        
        # Timestamps
        "created_at": now,
        "updated_at": now,
        "first_response_at": None,
        "resolved_at": None,
        "closed_at": None,
        
        # Resolution
        "resolution_notes": None,
        "root_cause": None,
        "store_confirmed": False,
        "payment_correction": pm_details,
        "fixed_owner": bool(pm_details),
        "store_confirmed_at": None,
        "store_feedback": None,
        "store_rating": None,
        
        # Attachments (compressed)
        "attachments": compressed_attachments,
        
        # Tags
        "tags": ["emergency"] if emergency else [],
        # pt.324
        "emergency": emergency,
        "emergency_due": (now + timedelta(hours=EMERGENCY_HOURS)).isoformat() if emergency else None,
    }
    if store_flow is not None:
        ticket_doc["store_flow"] = store_flow
    if plan_only:
        return ticket_doc
    
    await db.tickets.insert_one(ticket_doc)
    ticket_doc.pop("_id", None)
    if store_flow is not None and store_flow["direct"]:
        try:
            await on_arrival(ticket_number)
        except Exception as _me:  # noqa: BLE001
            logging.warning("[tickets] store-flow arrival e-mail failed: %s", _me)
    # pt.324 — tell the assignee (or the approver) straight away: WhatsApp + in-app
    try:
        if assigned_to:
            await notify_assigned(ticket_doc, assigned_to)
        elif pending_approval_by:
            await notify_approver(ticket_doc, pending_approval_by)
        if pm_details and pm_details.get("late"):  # pt.329 — late corrections reach Finance the moment they are raised
            from routes.ticket_payment import notify_finance
            await notify_finance(ticket_doc, "raised_late")
        if pm_details:  # pt.330 — same cashier again and again → Store Head + Finance
            from routes.ticket_payment import check_repeat_offender
            await check_repeat_offender(ticket_doc)
    except Exception as _ne:  # noqa: BLE001
        logging.warning("[tickets] assignment ping failed: %s", _ne)
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_number,
        "action": "created",
        "old_value": None,
        "new_value": "pending_approval",
        "performed_by": created_by,
        "performed_by_name": creator.get("name", created_by),
        "details": f"Ticket created: {ticket.title}" + (f" · Assigned to {assigned_to_name}: {why_first}" if why_first and assigned_to else ""),
        "created_at": now
    })
    
    from routes.ticket_escalation import escalation_plan_for
    ticket_doc["escalation_plan"] = await escalation_plan_for(ticket_doc)
    return {"success": True, "message": "Ticket created successfully", "ticket": ticket_doc}

async def _resolve_team_member_ids(employee_id: str) -> list:
    """Resolve the employee_ids that make up a manager/director's team.
    Manager → their store/branch staff; director/zonal/cluster → staff in their
    assigned branches; HOD → their department; top management → everyone; else
    falls back to manager_id direct reports."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not user:
        return []
    role = user.get("role", "employee")
    my_branch = user.get("branch_id")
    SENIOR = ["director", "cluster_director", "zonal_director", "coo", "md", "chairman", "hr", "superadmin"]
    if role in ("superadmin", "chairman", "md", "coo", "hr"):
        members = await db.users.find({"employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1}).to_list(1000)
    elif role in ("director", "cluster_director", "zonal_director"):
        branches = set()
        if my_branch:
            branches.add(my_branch)
        for b in await db.branches.find({"director_id": employee_id}, {"_id": 0, "branch_id": 1}).to_list(100):
            branches.add(b["branch_id"])
        for b in user.get("assigned_branches", []):
            branches.add(b)
        members = await db.users.find({"branch_id": {"$in": list(branches)}, "employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1}).to_list(1000) if branches else []
    elif role == "manager":
        members = await db.users.find({"$or": [{"manager_id": employee_id}, {"branch_id": my_branch, "role": {"$nin": SENIOR}}], "employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1}).to_list(1000) if my_branch else []
    elif role == "hod":
        dept = user.get("department")
        members = await db.users.find({"department": dept, "employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1}).to_list(1000) if dept else []
    else:
        members = await db.users.find({"manager_id": employee_id}, {"_id": 0, "employee_id": 1}).to_list(500)
    return [m["employee_id"] for m in members]


_DONE = ["closed", "rejected", "cancelled"]
PM_WORDS = re.compile(r"\b(cash\s*(?:[/&,+-]|and|to|or)?\s*card|card\s*(?:[/&,+-]|and|to|or)?\s*cash|payment[\s-]*mode|pay[\s-]*mode|mode\s+of\s+payment|wrong\s+(?:payment\s+)?mode)\b", re.I)
_LIST_PROJ = {"_id": 0, "attachments": 0, "setup_checklist": 0, "escalation_history": 0, "reply_nudges": 0}


async def _worklist(query: dict) -> list:
    """pt.536 — every unfinished ticket (oldest first) + the latest 50 finished ones; the app filters + sorts them."""
    open_ = await db.tickets.find({"$and": [query, {"status": {"$nin": _DONE}}]}, _LIST_PROJ).sort("created_at", 1).to_list(500)
    closed = await db.tickets.find({"$and": [query, {"status": {"$in": _DONE}}]}, _LIST_PROJ).sort("created_at", -1).limit(50).to_list(50)
    return open_ + closed


async def po_todo_ticket_ids(eid: str) -> list:
    """Tickets whose purchase request is fully approved and waits for a PO THIS person raises (the category's PO owners — else the
    Procurement team — and its Category Head). Read from the requests themselves, so it is right for requests approved before today too."""
    if not eid:
        return []
    from routes import procurement as proc
    rows = await db.proc_requisitions.find({"status": "approved", "po_id": None, "ticket_id": {"$nin": [None, ""]}, "request_type": {"$in": [None, "purchase"]}},
                                           {"_id": 0, "ticket_id": 1, "category_id": 1, "category_owner_ids": 1, "external_po": 1}).to_list(300)
    rows = [r for r in rows if not (r.get("external_po") or {}).get("po_number")]
    if not rows:
        return []
    settings, teams, out = await proc.get_settings(), {}, []
    for r in rows:
        cid = r.get("category_id") or ""
        if cid not in teams:
            teams[cid] = await proc.po_handler_ids({"category_id": cid}, settings)
        if eid in teams[cid] or eid in [str(x) for x in r.get("category_owner_ids") or []]:
            out.append(r["ticket_id"])
    return out


def _stamp_po_todo(rows: list, todo: list) -> list:
    """`proc_todo` → the app lists the ticket under 'To work on' with a 'Raise the PO' tag instead of 'Pending'."""
    for t in rows:
        if t.get("ticket_id") in todo and t.get("status") not in _DONE and not t.get("setup_for_pr"):
            t["proc_todo"] = True
    return rows


@router.get("/tickets/team/{employee_id}")
async def get_team_tickets(employee_id: str, status: Optional[str] = None, limit: int = 50, skip: int = 0, worklist: bool = False):
    """Get tickets created by the manager/director's team (their store/branch staff)."""
    team_ids = await _resolve_team_member_ids(employee_id)
    if not team_ids:
        return {"tickets": [], "total": 0, "team_count": 0}

    query = {"created_by": {"$in": team_ids}}
    if status:
        query["status"] = status
    if worklist:
        rows = await _worklist(query)
        return {"tickets": rows, "total": len(rows), "team_count": len(team_ids)}

    tickets = await db.tickets.find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    total = await db.tickets.count_documents(query)

    return {"tickets": tickets, "total": total, "team_count": len(team_ids)}

@router.get("/tickets/team-dashboard/{employee_id}")
async def get_team_ticket_dashboard(employee_id: str):
    """Get team ticket dashboard for managers/directors — shows team members with their ticket stats and escalated tickets."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = user.get("role", "employee")
    my_branch = user.get("branch_id")
    
    # Determine team members based on role
    team_ids = []
    if role in ("superadmin", "chairman", "md", "coo", "hr"):
        members = await db.users.find(
            {"employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}},
            {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "branch_id": 1, "department": 1, "profile_picture": 1}
        ).to_list(500)
    elif role in ("director", "cluster_director", "zonal_director"):
        assigned_branches = set()
        if my_branch:
            assigned_branches.add(my_branch)
        dir_branches = await db.branches.find({"director_id": employee_id}, {"_id": 0, "branch_id": 1}).to_list(100)
        for b in dir_branches:
            assigned_branches.add(b["branch_id"])
        for b in user.get("assigned_branches", []):
            assigned_branches.add(b)
        members = await db.users.find(
            {"branch_id": {"$in": list(assigned_branches)}, "employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}},
            {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "branch_id": 1, "department": 1, "profile_picture": 1}
        ).to_list(500) if assigned_branches else []
    elif role == "manager":
        members = await db.users.find(
            {"$or": [{"manager_id": employee_id}, {"branch_id": my_branch, "role": {"$nin": ["director", "cluster_director", "zonal_director", "coo", "md", "chairman", "hr", "superadmin"]}}], "employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}},
            {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "branch_id": 1, "department": 1, "profile_picture": 1}
        ).to_list(500) if my_branch else []
    elif role == "hod":
        dept = user.get("department")
        members = await db.users.find(
            {"department": dept, "employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}},
            {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "branch_id": 1, "department": 1, "profile_picture": 1}
        ).to_list(500) if dept else []
    else:
        members = []
    
    team_ids = [m["employee_id"] for m in members]
    
    # Get ticket stats for team
    team_ticket_stats = {}
    if team_ids:
        # Count open tickets per team member (created_by)
        pipeline = [
            {"$match": {"created_by": {"$in": team_ids}, "status": {"$nin": ["closed", "resolved", "rejected"]}}},
            {"$group": {"_id": "$created_by", "open_count": {"$sum": 1}}}
        ]
        for item in await db.tickets.aggregate(pipeline).to_list(500):
            team_ticket_stats.setdefault(item["_id"], {})["open_tickets"] = item["open_count"]
        
        # Count escalated tickets
        escalated_pipeline = [
            {"$match": {"created_by": {"$in": team_ids}, "status": "escalated"}},
            {"$group": {"_id": "$created_by", "count": {"$sum": 1}}}
        ]
        for item in await db.tickets.aggregate(escalated_pipeline).to_list(500):
            team_ticket_stats.setdefault(item["_id"], {})["escalated"] = item["count"]
        
        # Count SLA breached tickets
        now = datetime.now(timezone.utc)
        sla_pipeline = [
            {"$match": {"created_by": {"$in": team_ids}, "status": {"$nin": ["closed", "resolved", "rejected"]}, "sla_resolution_due": {"$lt": now}}},
            {"$group": {"_id": "$created_by", "count": {"$sum": 1}}}
        ]
        for item in await db.tickets.aggregate(sla_pipeline).to_list(500):
            team_ticket_stats.setdefault(item["_id"], {})["sla_breached"] = item["count"]
    
    # Build team member list with stats
    team_with_stats = []
    for m in members:
        eid = m["employee_id"]
        stats = team_ticket_stats.get(eid, {})
        team_with_stats.append({
            "employee_id": eid,
            "name": m.get("name", ""),
            "role": m.get("role", ""),
            "designation": m.get("designation", ""),
            "branch_id": m.get("branch_id", ""),
            "department": m.get("department", ""),
            "profile_picture": m.get("profile_picture", ""),
            "open_tickets": stats.get("open_tickets", 0),
            "escalated": stats.get("escalated", 0),
            "sla_breached": stats.get("sla_breached", 0),
        })
    
    # Get ALL escalated tickets for the team
    escalated_tickets = []
    if team_ids:
        escalated_tickets = await db.tickets.find(
            {"$or": [{"created_by": {"$in": team_ids}}, {"assigned_to": {"$in": team_ids}}], "status": "escalated"},
            {"_id": 0}
        ).sort("created_at", -1).limit(20).to_list(20)
    
    # Get ALL SLA breached tickets for the team
    sla_breached_tickets = []
    if team_ids:
        sla_breached_tickets = await db.tickets.find(
            {"created_by": {"$in": team_ids}, "status": {"$nin": ["closed", "resolved", "rejected"]}, "sla_resolution_due": {"$lt": now}},
            {"_id": 0}
        ).sort("sla_resolution_due", 1).limit(20).to_list(20)
    
    # Summary stats
    total_open = sum(s.get("open_tickets", 0) for s in team_ticket_stats.values())
    total_escalated = sum(s.get("escalated", 0) for s in team_ticket_stats.values())
    total_sla_breached = sum(s.get("sla_breached", 0) for s in team_ticket_stats.values())
    
    return {
        "team_count": len(members),
        "team_members": team_with_stats,
        "summary": {
            "total_open": total_open,
            "total_escalated": total_escalated,
            "total_sla_breached": total_sla_breached,
        },
        "escalated_tickets": escalated_tickets,
        "sla_breached_tickets": sla_breached_tickets,
    }


@router.get("/tickets")
async def get_tickets(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    category: Optional[str] = None,
    store_id: Optional[str] = None,
    assigned_to: Optional[str] = None,
    created_by: Optional[str] = None,
    routed_to_department: Optional[str] = None,
    pending_approval_by: Optional[str] = None,
    viewer_id: Optional[str] = None,
    limit: int = 50,
    skip: int = 0,
    worklist: bool = False,
    fields: Optional[str] = None,
):
    """Get tickets with filters + role-based visibility when viewer_id is provided"""
    query = {}
    
    if status:
        query["status"] = status
    if priority:
        query["priority"] = priority
    if category:
        query["category"] = category
    if store_id:
        query["store_id"] = store_id
    if assigned_to:
        query["assigned_to"] = assigned_to
    if created_by:
        query["created_by"] = created_by
    if routed_to_department:
        query["routed_to_department"] = routed_to_department
    if pending_approval_by:   # pt.596 — tickets waiting for several people at once
        query["$and"] = query.get("$and", []) + [{"$or": [{"pending_approval_by": pending_approval_by}, {"pending_approval_ids": pending_approval_by}]}]
    
    # Apply role-based visibility when viewer_id is provided
    if viewer_id:
        visibility_query = await _build_visibility_query(viewer_id)
        if visibility_query:
            # Merge visibility with existing query
            if "$or" in query and "$or" in visibility_query:
                query = {"$and": [query, visibility_query]}
            elif "$or" in visibility_query:
                query.update(visibility_query)
    if viewer_id:   # pt.586 — test tickets: only on the lists of the people in them (creator / approver / assignee)
        mine = {"$or": [{"is_test": {"$ne": True}}, {"created_by": viewer_id}, {"pending_approval_by": viewer_id}, {"pending_approval_ids": viewer_id}, {"assigned_to": viewer_id}]}
        query = {"$and": [query, mine]} if query else mine
    if worklist:  # pt.536 — IT Queue / All Tickets list: filters + urgent-first order happen in the app
        rows = await _worklist(query)
        if viewer_id or assigned_to:
            _stamp_po_todo(rows, await po_todo_ticket_ids(str(viewer_id or assigned_to)))
        return {"tickets": rows, "total": len(rows), "limit": len(rows), "skip": 0}
    
    tickets = await db.tickets.find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    total = await db.tickets.count_documents(query)
    from routes.ticket_desk import waiting_with   # pt.594 — who has it now, since when (portal dashboard)
    for t in tickets:
        t["waiting"] = waiting_with(t)
    if fields == "dash":   # pt.647 — the portal dashboard lists EVERY ticket (search / store-wise / employee-wise): only what its tables show
        tickets = [{k: t.get(k) for k in DASH_FIELDS} for t in tickets]
    
    return {"tickets": tickets, "total": total, "limit": limit, "skip": skip}


DASH_FIELDS = ("ticket_id", "title", "subject", "type_name", "created_by", "created_by_name", "store_id", "store_name", "department", "routed_to_department", "priority", "status",
               "created_at", "assigned_to", "assigned_to_name", "pending_approval_by", "pending_approval_by_name", "pending_approval_ids", "approval_resent", "is_test", "waiting")


# ── pt.648 — the dashboard's ticket list as an Excel sheet ──
EXPORT_HEADS = ("Ticket ID", "Subject", "Type", "Created by", "Employee ID", "Store", "Department", "Priority", "Status", "Created (UAE)", "Now with", "Waiting since (UAE)", "Assigned to",
                "Resolved (UAE)", "Closed (UAE)")
EXPORT_MAX = 20000


class TicketExportIn(BaseModel):
    ticket_ids: List[str]
    filters: Optional[str] = ""   # what the list was narrowed to, in words (written on the About sheet)


def tickets_excel(rows: list, about: list) -> bytes:
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Tickets"
    ws.append(list(EXPORT_HEADS))
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="7F1D1D")
    info = wb.create_sheet("About")
    for sheet, lines in ((ws, rows), (info, about)):
        for line in lines:
            sheet.append(list(line))
            for c in sheet[sheet.max_row]:
                if isinstance(c.value, str) and c.value.startswith("="):
                    c.data_type = "s"   # text somebody typed — never a formula
    for i, h in enumerate(EXPORT_HEADS, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, min(48, max([len(h)] + [len(str(r[i - 1] or "")) for r in rows]) + 2))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    info.column_dimensions["A"].width = 24
    info.column_dimensions["B"].width = 100
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.post("/tickets/export.xlsx")
async def export_tickets(body: TicketExportIn, request: Request):
    """The tickets of the portal dashboard's list — after its search, filters and period, in its order — as an Excel sheet.
    For whoever may open the Ticketing Dashboard; managers / employees are refused by the download rule (pt.576) anyway."""
    from fastapi.responses import Response
    from helpers.session_auth import require_admin
    from routes.ticket_desk import waiting_with
    from routes.ticket_escalation import _ddmm
    actor = await require_admin(request, "ticket-dashboard")
    ids = list(dict.fromkeys(str(i) for i in body.ticket_ids if i))[:EXPORT_MAX]
    if not ids:
        raise HTTPException(status_code=400, detail="No tickets to download — change the search, the filters or the period")
    found = {t["ticket_id"]: t async for t in db.tickets.find({"ticket_id": {"$in": ids}, "is_test": {"$ne": True}}, {"_id": 0, "attachments": 0, "description": 0, "setup_checklist": 0})}
    docs = [found[i] for i in ids if i in found]   # the order on screen
    people = [str(t.get("created_by") or "") for t in docs] + [str(actor.get("employee_id") or "")]
    names = {u["employee_id"]: u.get("name") or "" async for u in db.users.find({"employee_id": {"$in": list(set(people))}}, {"_id": 0, "employee_id": 1, "name": 1})}
    rows = []
    for t in docs:
        w, by = waiting_with(t) or {}, str(t.get("created_by") or "")
        rows.append([t["ticket_id"], t.get("subject") or t.get("title") or "", t.get("type_name") or "", names.get(by) or t.get("created_by_name") or by, by,
                     str(t.get("store_name") or t.get("store_id") or "").strip().upper() or "NO STORE", t.get("department") or t.get("routed_to_department") or "",
                     str(t.get("priority") or "medium").capitalize(), str(t.get("status") or "open").replace("_", " ").capitalize(), _ddmm(t.get("created_at")),
                     w.get("name") or "", w.get("since_ddmm") or "", t.get("assigned_to_name") or "", _ddmm(t.get("resolved_at")), _ddmm(t.get("closed_at"))])
    me = str(actor.get("employee_id") or "")
    about = [("Tickets in this file", len(rows)), ("Shown on the dashboard as", (body.filters or "All tickets").strip()[:600]), ("Downloaded (UAE)", _ddmm(datetime.now(timezone.utc))),
             ("Downloaded by", f"{names.get(me) or actor.get('name') or ''} ({me})")]
    day = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%Y-%m-%d")
    return Response(content=tickets_excel(rows, about), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="tickets-{day}.xlsx"'})


async def _build_visibility_query(viewer_id: str) -> dict:
    """Build MongoDB query filter based on viewer's role and ticket visibility settings."""
    viewer = await db.users.find_one({"employee_id": viewer_id}, {"_id": 0})
    if not viewer:
        return {"created_by": viewer_id}  # fallback: own tickets only
    
    role = viewer.get("role", "employee")
    branch_id = viewer.get("branch_id", "")
    
    # Check custom visibility overrides first
    override = await db.ticket_visibility_settings.find_one(
        {"employee_id": viewer_id}, {"_id": 0}
    )
    if override:
        level = override.get("visibility_level", "own")
        if level == "all":
            return {}  # No filter — see everything
        elif level == "branch":
            return {"$or": [
                {"store_id": branch_id},
                {"created_by": viewer_id},
                {"assigned_to": viewer_id},
                {"pending_approval_by": viewer_id}, {"pending_approval_ids": viewer_id},  # pt.568 — approvers always see what waits for them
            ]}
        elif level == "own":
            return {"$or": [
                {"created_by": viewer_id},
                {"assigned_to": viewer_id},
                {"pending_approval_by": viewer_id}, {"pending_approval_ids": viewer_id},
            ]}
    
    # Data-driven scope for branch leaders & department heads (derived from
    # Branch Management + Department Heads; overrides role defaults).
    led_branches = await get_branches_led_by(viewer_id)
    dept = viewer.get("department")
    is_dept_head = bool(dept) and (await get_department_head(dept)) == viewer_id
    if led_branches or is_dept_head:
        clauses = [
            {"created_by": viewer_id},
            {"assigned_to": viewer_id},
            {"pending_approval_by": viewer_id}, {"pending_approval_ids": viewer_id},
        ]
        if led_branches:
            clauses.append({"store_id": {"$in": led_branches}})
        if is_dept_head:
            members = await db.users.find({"department": dept, **ACTIVE_FILTER}, {"_id": 0, "employee_id": 1}).to_list(2000)
            clauses.append({"created_by": {"$in": [m["employee_id"] for m in members]}})
            # Match helpdesk routing department names (e.g. HR dept
            # "FINANCE & ACCOUNTS" -> ticket dept "Finance Department").
            troutes = ticket_departments_for(dept)
            if troutes:
                clauses.append({"routed_to_department": {"$in": troutes}})
                clauses.append({"department": {"$in": troutes}})
        return {"$or": clauses}
    
    # Check role-based visibility defaults
    defaults = await db.ticket_visibility_settings.find_one(
        {"role": role, "employee_id": {"$exists": False}}, {"_id": 0}
    )
    if defaults:
        level = defaults.get("visibility_level", "own")
        if level == "all":
            return {}
        elif level == "branch":
            return {"$or": [
                {"store_id": branch_id},
                {"created_by": viewer_id},
                {"assigned_to": viewer_id},
                {"pending_approval_by": viewer_id}, {"pending_approval_ids": viewer_id},  # pt.568 — approvers always see what waits for them
            ]}
        elif level == "own":
            return {"$or": [
                {"created_by": viewer_id},
                {"assigned_to": viewer_id},
                {"pending_approval_by": viewer_id}, {"pending_approval_ids": viewer_id},
            ]}
    
    # Hardcoded fallback defaults if no settings exist
    if role == "superadmin":
        return {}  # See all
    elif role in ["coo", "md", "chairman"]:
        return {}  # Top management sees all by default
    elif role == "hr":
        return {}  # HR sees all for helpdesk management
    elif role in ["director", "cluster_director", "zonal_director", "branch_director"]:
        return {"$or": [
            {"store_id": branch_id},
            {"created_by": viewer_id},
            {"assigned_to": viewer_id},
            {"pending_approval_by": viewer_id}, {"pending_approval_ids": viewer_id},
        ]}
    elif role in ["it_engineer", "it_manager"]:
        return {"$or": [
            {"assigned_to": viewer_id},
            {"status": {"$in": ["approved", "pending_approval"]}},
            {"created_by": viewer_id},
        ]}
    elif role == "manager":
        # Managers see ALL helpdesk tickets (owner policy 2026-06 — same as CRM).
        # Admins can still narrow this per-role/per-user in Visibility Settings.
        return {}
    else:
        # Regular employees: own tickets only
        return {"$or": [
            {"created_by": viewer_id},
            {"assigned_to": viewer_id},
            {"pending_approval_by": viewer_id}, {"pending_approval_ids": viewer_id},
        ]}

@router.get("/tickets/{ticket_id}")
async def get_ticket(ticket_id: str, request: Request):
    """Get single ticket details"""
    ticket = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    # Get comments
    comments = await db.ticket_comments.find({"ticket_id": ticket_id}, {"_id": 0}).sort("created_at", 1).to_list(100)
    
    # Get activity log
    activity = await db.ticket_activity.find({"ticket_id": ticket_id}, {"_id": 0}).sort("created_at", -1).to_list(50)
    
    from routes.ticket_escalation import escalation_plan_for
    from routes.ticket_actions import reopen_state
    from routes.ticket_jobs import confirmation_state
    from helpers.session_auth import current_actor
    _actor = dict(current_actor(request) or {})
    _viewer = str(_actor.get("employee_id") or "")
    ticket["escalation_plan"] = await escalation_plan_for(ticket)
    for _a in ticket.get("attachments") or []:  # pt.506 — files kept on the old server disk were lost on restart
        if _a.get("attachment_id"):
            _a["missing"] = not _a.get("storage_path") and not (_a.get("file_path") and Path(_a["file_path"]).exists())
            _a.pop("file_path", None)
            _a.pop("storage_path", None)
    ticket["reopen"] = await reopen_state(ticket, _viewer)
    from routes.ticket_delete import can_delete   # pt.585 — SuperAdmin / 007: delete a test or mistaken ticket
    ticket["can_delete"] = can_delete(_actor)
    ticket["can_send_to_procurement"] = await can_send_to_procurement(ticket, _viewer)   # pt.626
    ticket["proc_action"] = await proc_action_for(ticket, _viewer)   # approved purchase waiting for its PO → work for the PO handler
    from routes.ticket_edit import edit_rights   # pt.588 — raiser edits · approver / IT fix the type within the department
    ticket["edit_rights"] = await edit_rights(ticket, _actor)
    from routes.ticket_extra_approval import can_ask_extra   # pt.595
    ticket["can_ask_extra"] = await can_ask_extra(ticket, _actor or {})
    from routes.ticket_training import training_state   # pt.612 — escalate to the L&D planner · training date + plan
    ticket["training_state"] = await training_state(ticket, request)
    ticket["confirmation"] = await confirmation_state(ticket)
    from routes.ticket_purchase_gate import gate_state   # pt.650 — Supply Chain purchase: approval → Procurement
    ticket["purchase_gate_state"] = await gate_state(ticket, _viewer)
    from routes.ticket_item_handover import handover_state, person_may_confirm   # pt.650 — an item was handed over
    ticket["item_handover_state"] = await handover_state(ticket, _actor)
    if ticket["confirmation"]:
        ticket["confirmation"]["person_may_confirm"] = await person_may_confirm(ticket, _viewer)
    from routes.ticket_jobs import sla_state
    ticket["sla"] = sla_state(ticket, datetime.now(timezone.utc))
    from routes.ticket_rating import rating_state  # pt.330
    ticket["rating"] = await rating_state(ticket, _actor)
    from routes.ticket_payment import ticket_repeat_state  # pt.332 — coaching note / Finance review on the repeat-offender alert
    ticket["repeat"] = await ticket_repeat_state(ticket, _actor)
    try:   # pt.625 — waiting for approval: what the approver was sent, and did it go
        from routes.ticket_approver_alerts import told
        ticket["approver_told"] = await told(ticket)
    except Exception as _ae:  # noqa: BLE001
        logging.getLogger(__name__).warning("[tickets] approver alerts failed for %s: %s", ticket_id, _ae)
        ticket["approver_told"] = None
    try:   # pt.628 — open with a handler: what the handler was sent, and did it go
        from routes.ticket_handler_mail import told as _handler_told
        ticket["handler_told"] = await _handler_told(ticket)
    except Exception as _he:  # noqa: BLE001
        logging.getLogger(__name__).warning("[tickets] handler alerts failed for %s: %s", ticket_id, _he)
        ticket["handler_told"] = None
    from routes.ticket_timeline import build_timeline  # pt.341 — "Where is my request?"
    try:
        ticket["timeline"] = await build_timeline(ticket)
    except Exception as _te:  # noqa: BLE001
        logging.getLogger(__name__).warning("[tickets] timeline failed for %s: %s", ticket_id, _te)
        ticket["timeline"] = None
    # pt.539 — internal notes (e.g. a looped-in department's answer) are for staff only, not the requester / store
    staff = _viewer in {str(x.get("employee_id")) for x in ticket.get("looped_in") or []}
    if not staff:
        try:
            await _it_side(ticket, request)
            staff = True
        except HTTPException:
            staff = False
    if not staff:
        comments = [c for c in comments if not c.get("is_internal")]
        activity = [a for a in activity if a.get("action") not in ("looped_in", "loop_in_done")]
        ticket.pop("looped_in", None)
        ticket.pop("handovers", None)
    return {"ticket": ticket, "comments": comments, "activity": activity}


class SendToProcurementIn(BaseModel):
    """pt.306 — IT hands a hardware / software need over to Procurement as a Purchase Request."""
    description: Optional[str] = ""
    qty: Optional[float] = 1
    est_unit_price: Optional[float] = 0
    justification: Optional[str] = ""
    category_id: Optional[str] = None
    needed_by: Optional[str] = None
    lines: Optional[List[dict]] = None   # pt.573 — several devices on one ticket: [{description, qty, est_unit_price}] → one request line each


class HardwareDecisionIn(BaseModel):
    decision: str
    note: Optional[str] = ""


async def _it_side(ticket: dict, request: Request) -> dict:
    """The team the ticket is routed to (e.g. 'IT Department' ⇐ HR dept 'IT'), the assignee, or an admin — never the requester."""
    from helpers.session_auth import current_actor, actor_rank
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    eid = str(actor.get("employee_id") or "")
    me = await db.users.find_one({"employee_id": eid}, {"_id": 0, "department": 1, "name": 1}) or {}
    routed = str(ticket.get("routed_to_department") or ticket.get("department") or "")
    allowed = actor_rank(actor) >= 1000 or ticket.get("assigned_to") == eid or (bool(routed) and routed in ticket_departments_for(me.get("department") or ""))
    if not allowed:
        raise HTTPException(status_code=403, detail="Only the IT team handling this ticket (or an admin) can do this")
    actor["name"] = actor.get("name") or me.get("name") or eid
    return actor


# pt.626 — owner (09/12/2026): 'Send to Procurement' is the IT team's on IT tickets; 007 on every ticket; Vibin (006) on gold and
# diamond tickets; Nithin (005) on marketing tickets. The other management / Super Admin accounts no longer have it by role.
# pt.627 — owner (08/12/2026, on an HR ticket): the button only on tickets where something can be bought — IT, gold, diamond, marketing,
# and (007 only) maintenance and general inventory. Never on HR, Finance, Operations, Investment or General tickets, for anyone.
PROC_ALL = ("007",)
PROC_SENDERS = {"inventory_gold": ("006",), "inventory_diamond": ("006",), "marketing": ("005",), "maintenance": (), "inventory_general": ()}
PROC_OPEN = ("open", "approved", "assigned", "in_progress", "waiting_user", "escalated")


def proc_ticket(ticket: dict) -> bool:
    cat = str(ticket.get("category") or "")
    return cat.startswith("it_") or cat in PROC_SENDERS


async def may_send_to_procurement(ticket: dict, eid: str) -> bool:
    cat = str(ticket.get("category") or "")
    if not eid or not proc_ticket(ticket):
        return False
    if cat.startswith("inventory_"):   # pt.650 — Supply Chain: Vibin approves the purchase first, then the person in Procurement who has the ticket raises the request
        from routes.ticket_purchase_gate import may_raise
        return may_raise(ticket, eid)
    if eid in PROC_ALL or eid in PROC_SENDERS.get(cat, ()):
        return True
    if not cat.startswith("it_"):
        return False
    if str(ticket.get("assigned_to") or "") == eid:
        return True
    me = await db.users.find_one({"employee_id": eid}, {"_id": 0, "department": 1}) or {}
    routed = str(ticket.get("routed_to_department") or ticket.get("department") or "")
    return bool(routed) and routed in ticket_departments_for(me.get("department") or "")


async def can_send_to_procurement(ticket: dict, eid: str) -> bool:
    """The button on the ticket: the right person, and the ticket still open, not with Procurement already, not their own,
    and a hardware ticket decided as 'Replace (buy)'."""
    lp = ticket.get("linked_pr") or {}
    if lp and lp.get("status") not in ("cancelled", "rejected"):
        return False
    if str(ticket.get("category") or "").startswith("inventory_"):   # pt.650 — approved by the SCM head and held by this person in Procurement
        return await may_send_to_procurement(ticket, eid)
    if ticket.get("status") not in PROC_OPEN or str(ticket.get("created_by") or "") == eid:
        return False
    if ticket.get("category") == "it_hardware" and (ticket.get("hardware_decision") or {}).get("decision") != "buy":
        return False
    return await may_send_to_procurement(ticket, eid)


async def proc_action_for(ticket: dict, eid: str) -> Optional[dict]:
    """The purchase request behind this ticket is fully approved and waits for its PO → the PO handler sees 'raise the PO' on the ticket."""
    lp = ticket.get("linked_pr") or {}
    if not eid or not lp.get("pr_id") or ticket.get("setup_for_pr") or ticket.get("status") in _DONE:
        return None
    from routes import procurement as proc
    pr = await db.proc_requisitions.find_one({"pr_id": lp["pr_id"]}, {"_id": 0, "pr_id": 1, "number": 1, "status": 1, "po_id": 1, "external_po": 1, "request_type": 1, "category_id": 1, "category_owner_ids": 1, "approved_est_total": 1})
    if not pr or pr.get("status") != "approved" or pr.get("po_id") or (pr.get("external_po") or {}).get("po_number") or (pr.get("request_type") or "purchase") != "purchase":
        return None
    from routes.ticket_purchase_gate import owner_id as _gate_owner
    if eid not in await proc.po_handler_ids(pr) and eid != _gate_owner(ticket):
        return None
    return {"kind": "create_po", "pr_id": pr["pr_id"], "number": pr.get("number"), "approved_total": pr.get("approved_est_total"),
            "label": f"{pr.get('number')} is fully approved — put the supplier's quotation on it and raise the purchase order"}


@router.post("/tickets/{ticket_id}/hardware-decision")
async def set_hardware_decision(ticket_id: str, body: HardwareDecisionIn, request: Request):
    """pt.308 — IT records Repair / Replace (buy) / Reuse spare on a hardware ticket. 'Replace (buy)' unlocks Send to Procurement."""
    ticket = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if ticket.get("status") in ("closed", "resolved", "pending_confirmation", "pending_procurement", "ready_for_collection"):
        raise HTTPException(status_code=400, detail=f"The decision cannot change while the ticket is '{ticket.get('status')}'")
    d = (body.decision or "").strip().lower()
    if d not in HARDWARE_DECISIONS:
        raise HTTPException(status_code=400, detail="decision must be repair, buy or reuse")
    actor = await _it_side(ticket, request)
    now = datetime.now(timezone.utc)
    dec = {"decision": d, "label": HARDWARE_DECISIONS[d], "note": (body.note or "").strip(), "by": str(actor.get("employee_id")), "by_name": actor.get("name") or "", "at": now}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"hardware_decision": dec, "updated_at": now}})
    prev = (ticket.get("hardware_decision") or {}).get("label") or ""
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "hardware_decision", "old_value": prev, "new_value": dec["label"], "performed_by": dec["by"],
                                         "performed_by_name": dec["by_name"], "details": f"IT decision: {dec['label']}" + (f" — {dec['note']}" if dec["note"] else ""), "created_at": now})
    if ticket.get("created_by") and ticket["created_by"] != dec["by"]:
        try:
            await create_notification(title=f"{ticket.get('ticket_number')} · IT decision: {dec['label']}",
                                      message={"repair": "IT will repair your device.", "buy": "IT will raise a purchase for a replacement.", "reuse": "IT will issue a spare unit."}[d] + (f" Note: {dec['note']}" if dec["note"] else ""),
                                      notification_type="ticket_update", recipient_employee_id=ticket["created_by"], reference_type="ticket", reference_id=ticket_id)
        except Exception as _e:  # noqa: BLE001
            logging.getLogger(__name__).warning(f"[tickets] decision notification failed: {_e}")
    return {"success": True, "hardware_decision": dec}


@router.post("/tickets/{ticket_id}/send-to-procurement")
async def send_ticket_to_procurement(ticket_id: str, body: SendToProcurementIn, request: Request):
    """The IT team on an IT ticket (pt.626 / 627: + 007, Vibin on gold / diamond, Nithin on marketing; 007 on maintenance / general inventory) converts the ticket into a
    submitted Purchase Request on behalf of the requester. Ticket → 'With Procurement'; the PR mirrors its progress back onto the ticket."""
    from routes import procurement as proc
    ticket = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    lp = ticket.get("linked_pr") or {}
    from routes.ticket_purchase_gate import gate as _gate, scm_ticket
    _approved = scm_ticket(ticket) and bool(_gate(ticket).get("approved"))   # pt.650 — approved by the SCM head; the purchase request is still to be raised
    if (ticket.get("status") == "pending_procurement" and not _approved) or (lp and lp.get("status") not in ("cancelled", "rejected")):
        raise HTTPException(status_code=409, detail=f"This ticket is already with Procurement ({lp.get('number') or 'PR'})")
    if ticket.get("status") in ("closed", "resolved", "rejected", "pending_confirmation", "ready_for_collection"):
        raise HTTPException(status_code=400, detail=f"A ticket in status '{ticket.get('status')}' cannot be sent to Procurement")
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    eid = str(actor.get("employee_id") or "")
    _it = str(ticket.get("category") or "").startswith("it_")
    if scm_ticket(ticket) and not await may_send_to_procurement(ticket, eid):
        _own = (_gate(ticket).get("owner") or {}).get("name")
        raise HTTPException(status_code=403, detail=(f"{_own} has this ticket in Procurement — take it over first to raise the purchase request" if _own else "Take this ticket over first to raise the purchase request")
                            if _approved else "The Supply Chain head has to approve this purchase first — then Procurement raises the request")
    if not await may_send_to_procurement(ticket, eid):
        raise HTTPException(status_code=403, detail="Only the IT team handling this ticket can send it to Procurement" if _it else "Your account cannot send this ticket to Procurement"
                            if proc_ticket(ticket) else "This kind of ticket cannot be sent to Procurement")
    actor["name"] = actor.get("name") or (await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1}) or {}).get("name") or eid
    _who = f"IT ({actor['name']})" if _it and eid not in PROC_ALL else actor["name"]
    # pt.308 — hardware tickets need IT's Repair-or-Buy call first; only 'Replace (buy)' goes to Procurement
    if ticket.get("category") == "it_hardware" and (ticket.get("hardware_decision") or {}).get("decision") != "buy":
        raise HTTPException(status_code=400, detail="Record the Repair-or-Buy decision as 'Replace (buy)' before sending this to Procurement")
    lines = None
    if body.lines:
        try:
            lines = [{"description": str(x.get("description") or "").strip(), "qty": float(x.get("qty") or 1), "est_unit_price": float(x.get("est_unit_price") or 0)} for x in body.lines[:10]]
        except (TypeError, ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="Each item needs a name, a quantity and an estimated unit price")
        if not lines or any(not x["description"] or x["qty"] <= 0 or x["est_unit_price"] <= 0 for x in lines):
            raise HTTPException(status_code=400, detail="Each item needs a name, a quantity above zero and an estimated unit price (AED) so the Budget Controller can check it")
    elif not body.est_unit_price or float(body.est_unit_price) <= 0:
        raise HTTPException(status_code=400, detail="An estimated unit price (AED) is required so the Budget Controller can check it")
    pr = await proc.create_pr_from_ticket(ticket, actor, description=body.description or "", qty=body.qty or 1, est_unit_price=body.est_unit_price or 0,
                                          justification=body.justification or "", category_id=body.category_id, needed_by=body.needed_by, lines=lines)
    # pt.336 — request tracker: a big moment → requester gets WhatsApp (+ the person it is for, in-app)
    try:
        from routes.ticket_escalation import tracker
        from routes import procurement_alerts as _pa
        waiting = ", ".join(p.get("name") or p["employee_id"] for p in await _pa.stage_approvers(pr["status"], await proc.get_settings(), pr)) if pr["status"] in _pa.STAGE_LABEL else ""
        item = str(((pr.get("lines") or [{}])[0]).get("description") or "item").split("—")[0].strip()
        await tracker(ticket, f"🛒 Sent to Procurement · {pr['number']}",
                      f"{_who} raised purchase request {pr['number']} for your {item.lower()} ({ticket.get('ticket_number')}). First approval: {proc.STAGE_LABELS.get(pr['status'], pr['status'])}"
                      + (f" — {waiting}" if waiting else "") + ". You will be updated in the app at every step, and on WhatsApp when it is fully approved and when it arrives.",
                      "ticket_procurement", whatsapp=True)
    except Exception as _e:  # noqa: BLE001
        logging.getLogger(__name__).warning(f"[tickets] procurement tracker failed: {_e}")
    fresh = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    return {"success": True, "message": f"Purchase Request {pr['number']} raised — awaiting {proc.STAGE_LABELS.get(pr['status'], pr['status'])}",
            "pr": {k: pr.get(k) for k in ("pr_id", "number", "status", "est_total", "category_name", "branch")}, "linked_pr": (fresh or {}).get("linked_pr"), "ticket_status": (fresh or {}).get("status")}

@router.get("/tickets/tab-counts/{employee_id}")
@cached("tickets", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def get_ticket_tab_counts(employee_id: str, role: str = "employee"):
    """Get counts for each ticket tab for badge display. Respects RBAC permissions."""
    counts = {}
    
    # Check user's RBAC permissions for helpdesk
    helpdesk_perms = await get_user_permissions(employee_id, "helpdesk")
    has_full_access = "assign" in helpdesk_perms or "update" in helpdesk_perms
    
    # My Tickets - tickets created by user, assigned to user, or pending their approval
    todo = await po_todo_ticket_ids(employee_id)
    my_query = {"$or": [
        {"created_by": employee_id},
        {"assigned_to": employee_id},
        *([{"ticket_id": {"$in": todo}}] if todo else []),
    ]}
    my_query["status"] = {"$nin": ["closed", "resolved", "rejected"]}
    counts["my-tickets"] = await db.tickets.count_documents(my_query)
    
    # Team Tickets - tickets from direct reports (for managers/directors)
    if role in ["manager", "director", "cluster_director", "zonal_director", "hod"]:
        team_ids = await _resolve_team_member_ids(employee_id)
        if team_ids:
            counts["team-tickets"] = await db.tickets.count_documents({
                "created_by": {"$in": team_ids},
                "status": {"$nin": ["closed", "resolved", "rejected"]}
            })
    
    # Pending Approval - tickets pending THIS user's approval (pt.568 — for everyone something waits for, whatever their role / access)
    counts["pending"] = await db.tickets.count_documents({
        "status": "pending_approval",
        "pending_approval_by": employee_id
    })
    
    # IT Queue - only if user has assign permission
    if has_full_access and role in ["it_engineer", "it_manager", "hr", "coo", "superadmin"]:
        it_query = {"status": {"$in": ["approved", "assigned", "in_progress"]}}
        vis_q = await _build_visibility_query(employee_id)
        if vis_q:
            it_query = {"$and": [it_query, vis_q]} if "$or" in vis_q else {**it_query, **vis_q}
        counts["it-queue"] = await db.tickets.count_documents(it_query)
    
    # All Tickets - only if user has full access
    if has_full_access and role in ["it_manager", "hr", "coo", "chairman", "superadmin"]:
        all_query = {"status": {"$nin": ["closed", "resolved", "rejected"]}}
        vis_q = await _build_visibility_query(employee_id)
        if vis_q:
            all_query = {"$and": [all_query, vis_q]} if "$or" in vis_q else {**all_query, **vis_q}
        counts["all"] = await db.tickets.count_documents(all_query)
    
    return counts

def _session_id(request: Optional[Request], claimed: str) -> str:
    """Calls from the app act as the signed-in person, whatever name the client sent.
    In-process callers (one-tap links, the desk) pass no request and the ID they already verified."""
    if request is None:
        return claimed
    from helpers.session_auth import actor_id
    return actor_id(request)


_CONFIRM_ROLES = {"director", "cluster_director", "zonal_director", "coo", "superadmin"}
_INLINE_ATTACHMENT_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "application/pdf"}


async def _guard_confirmer(ticket: dict, request: Request) -> None:
    """Confirm / 'not fixed' from the app: the person who raised it, a store head / COO / admin, or the escalation list — never the engineer who fixed it."""
    from helpers.session_auth import current_actor, actor_rank
    from routes.ticket_store_confirm import may_confirm_escalated
    actor = current_actor(request)
    if actor_rank(actor) >= 1000:
        return
    me = str(actor.get("employee_id") or "")
    raised = me == str(ticket.get("created_by") or "")
    if ticket.get("setup_for_pr") and not raised:   # a device / software setup closes when the person who receives it confirms the hand-over — nobody else
        raise HTTPException(status_code=403, detail=f"Only {ticket.get('created_by_name') or 'the person receiving this setup'} can confirm the hand-over — the ticket closes when they do")
    if not raised and me in (str(ticket.get("assigned_to") or ""), str(ticket.get("resolved_by") or "")):
        raise HTTPException(status_code=403, detail="You cannot confirm your own fix — the person who raised the ticket has to")
    from routes.ticket_item_handover import extra_confirmer   # pt.650 — the named receiver of a hand-over · Head Office: the requester's manager
    if not (raised or (actor.get("role") or "").strip().lower() in _CONFIRM_ROLES or await may_confirm_escalated(me) or await extra_confirmer(ticket, me)):
        raise HTTPException(status_code=403, detail="Only the person who raised this ticket (or the store head) can confirm it")


async def _guard_decider(ticket: dict, actor_id: str, verb: str) -> None:
    """pt.516 — outside the store / KYC chains only the named approver decides (admins and 007 on behalf); nobody approves their own ticket."""
    if (ticket.get("store_flow") or {}).get("steps"):
        return  # the chain checks whose turn it is
    from routes.ticket_store_flow import _can_override
    pend = str(ticket.get("pending_approval_by") or "")
    override = await _can_override(actor_id)
    if str(actor_id) == str(ticket.get("created_by") or "") and not override:
        raise HTTPException(status_code=403, detail=f"You cannot {verb} your own ticket — it waits for {ticket.get('pending_approval_by_name') or 'your approver'}")
    if pend and str(actor_id) != pend and not override:
        raise HTTPException(status_code=403, detail=f"Waiting for {ticket.get('pending_approval_by_name') or pend} to {verb} this ticket")


@router.post("/tickets/{ticket_id}/approve")
async def approve_ticket(ticket_id: str, approved_by: str = "", request: Request = None):
    """pt.594 — every refused approval attempt is written to the ticket's activity, so 'I approved it' is never invisible."""
    approved_by = _session_id(request, approved_by)
    try:
        return await _approve_ticket(ticket_id, approved_by)
    except HTTPException as e:
        if approved_by and e.status_code in (400, 403, 409) and await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 1}):
            u = await db.users.find_one({"employee_id": approved_by}, {"_id": 0, "name": 1}) or {}
            await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "approve_refused", "performed_by": approved_by,
                                                 "performed_by_name": u.get("name") or approved_by, "details": f"Approval attempt not recorded: {e.detail}", "created_at": datetime.now(timezone.utc)})
        raise


async def _approve_ticket(ticket_id: str, approved_by: str = ""):
    """Manager/Director/HOD approves the ticket, then auto-routes to configured assignee"""
    if not approved_by:
        raise HTTPException(status_code=400, detail="approved_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] != "pending_approval":
        raise HTTPException(status_code=400, detail="Ticket is not pending approval")
    
    from routes.ticket_extra_approval import on_extra_decided   # pt.595 — IT asked one more leader: their approval sends it back to IT
    extra = await on_extra_decided(ticket, approved_by, "approve")
    if extra:
        return extra
    approver = await db.users.find_one({"employee_id": approved_by}, {"_id": 0})
    now = datetime.now(timezone.utc)
    # pt.329 — payment-mode corrections: only the named approver (or admin / COO) may approve (checked before any chain step is written)
    from routes.ticket_payment import is_pm, can_approve
    pm = is_pm(ticket)
    if pm and not await can_approve(ticket, approved_by):
        raise HTTPException(status_code=403, detail=f"Only {ticket.get('pending_approval_by_name') or 'the named approver'} can approve this payment-mode correction")
    await _guard_decider(ticket, approved_by, "approve")
    # pt.506 — store IT / Finance chain: store manager → store director; only the last approval hands it to the department
    from routes.ticket_store_flow import advance as store_flow_advance, on_arrival
    step = await store_flow_advance(ticket, approved_by)
    if step and not step["done"]:
        return {"success": True, "message": step["message"], "next_approver": step["next"]}
    
    # After approval, auto-assign to configured routing Level 1 assignee
    routing = await db.ticket_routing_settings.find_one({"category": ticket.get("category")}, {"_id": 0})
    assigned_to = None
    assigned_to_name = None
    type_route = None
    new_status = "approved"
    
    from routes.ticket_type_route import first_person, type_line   # pt.638 — the issue type's own person, else Level 1
    owner = (ticket.get("payment_correction") or {}).get("owner") or {} if pm else {}
    first = await first_person(await type_line(ticket.get("category"), ticket.get("type_code")), routing, bool(ticket.get("emergency")), commit=not owner.get("employee_id"),
                               category=None if owner.get("employee_id") else ticket.get("category"))
    why_first = first.get("note")
    support_group = None
    if first["employee_id"]:
        assigned_to, assigned_to_name, type_route, new_status = first["employee_id"], first["name"], first["route"], "assigned"
        support_group = first.get("group")
    if owner.get("employee_id"):  # the fixed owner takes it
        assigned_to, assigned_to_name, new_status, type_route, why_first = owner["employee_id"], owner.get("name") or "", "assigned", None, None
    
    update_fields = {
        "status": new_status,
        "approved_by": approved_by,
        "approved_by_name": approver.get("name", approved_by) if approver else approved_by,
        "approved_at": now,
        "updated_at": now
    }
    pend = str(ticket.get("pending_approval_by") or "")
    if pend and pend != str(approved_by):   # pt.587 — admin / 007 approving for the named approver
        update_fields["approved_on_behalf_of"] = {"employee_id": pend, "name": ticket.get("pending_approval_by_name") or pend}
    
    if assigned_to:
        update_fields["assigned_to"] = assigned_to
        update_fields["assigned_to_name"] = assigned_to_name
        update_fields["assigned_by"] = "system"
        update_fields["assigned_at"] = now
        update_fields["type_route"] = type_route
        update_fields["support_group"] = support_group if not pm else None
        update_fields["escalation_level"] = 1
        update_fields["escalation_history"] = [{"level": 1, "employee_id": assigned_to, "employee_name": assigned_to_name, "assigned_at": now.isoformat(), **({"reason": why_first} if why_first else {})}]
    if pm:
        update_fields["payment_correction.approved_at"] = now.isoformat()
        update_fields["payment_correction.approved_by"] = approved_by
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": update_fields}
    )
    if pm and (ticket.get("payment_correction") or {}).get("tier") != "same_day":
        try:
            from routes.ticket_payment import notify_finance
            await notify_finance({**ticket, **{k: v for k, v in update_fields.items() if "." not in k}}, "approved", by_name=update_fields["approved_by_name"])
        except Exception as _fe:  # noqa: BLE001
            logging.warning("[tickets] finance ping failed: %s", _fe)
    # pt.324 — the Level-1 assignee is pinged the moment the approval lands
    if assigned_to:
        try:
            from routes.ticket_escalation import notify_assigned
            await notify_assigned({**ticket, **update_fields}, assigned_to, approved_by_name=update_fields["approved_by_name"])
        except Exception as _ne:  # noqa: BLE001
            logging.warning("[tickets] assignment ping failed: %s", _ne)
    # pt.336 — request tracker (quiet hop): the requester + the person it is for hear the need was approved and who holds it now
    if not pm:
        try:
            from routes.ticket_escalation import tracker
            _dept = ticket.get("routed_to_department") or "IT"
            nxt = f"now with {_dept} ({assigned_to_name})" if assigned_to else f"now in the {_dept} queue"
            what = (" to check for a spare device or raise the purchase" if ticket.get("type_code") in DEVICE_TYPE_CODES else "")
            await tracker({**ticket, **update_fields}, f"✅ {ticket_id} approved by {update_fields['approved_by_name']}", f"Your request was approved by {update_fields['approved_by_name']} — {nxt}{what}.", "ticket_approved", whatsapp=False)
        except Exception as _te:  # noqa: BLE001
            logging.warning("[tickets] approval tracker failed: %s", _te)
    
    # Log approval activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "approved",
        "old_value": "pending_approval",
        "new_value": new_status,
        "performed_by": approved_by,
        "performed_by_name": approver.get("name", approved_by) if approver else approved_by,
        "details": f"Ticket approved by {approver.get('name', approved_by) if approver else approved_by}" + (f" on behalf of {update_fields['approved_on_behalf_of']['name']}" if update_fields.get("approved_on_behalf_of") else "") + (f" and assigned to {assigned_to_name}" if assigned_to else "") + (f" ({why_first})" if why_first and assigned_to else ""),
        "created_at": now
    })
    if step:
        try:
            await on_arrival(ticket_id)
        except Exception as _me:  # noqa: BLE001
            logging.warning("[tickets] store-flow arrival e-mail failed: %s", _me)
    
    return {"success": True, "message": "Ticket approved" + (f" and assigned to {assigned_to_name}" if assigned_to else "")}

class ApproveAllIn(BaseModel):
    ticket_ids: Optional[List[str]] = None  # pt.568 — only the ticked ones; empty / missing = everything waiting for me


@router.post("/tickets/approve-all")
async def approve_all_waiting(request: Request, from_id: str = "", body: Optional[ApproveAllIn] = None):
    """pt.568 — the signed-in approver approves every ticket waiting for them (or only the ticked `ticket_ids`, or only those raised by `from_id`)."""
    from helpers.session_auth import current_actor
    from routes.approval_adapters import approve_all_tickets
    eid = str((current_actor(request) or {}).get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Sign in first")
    r = await approve_all_tickets(eid, str(from_id or ""), [str(x) for x in (body.ticket_ids or [])] if body else None)
    if not r["approved"] and not r["failed"]:
        return {"success": True, **r, "message": "Nothing is waiting for your approval"}
    return {"success": True, **r, "message": f"Approved {len(r['approved'])} ticket{'' if len(r['approved']) == 1 else 's'}" + (f" · {len(r['failed'])} could not be approved: {r['failed'][0]['error']}" if r["failed"] else "")}


RESEND_GAP_MIN = 10   # pt.569 — one fresh link per ticket every 10 minutes (taps by several people don't flood the approver)


@router.post("/tickets/{ticket_id}/resend-approval")
async def resend_approval_link(ticket_id: str, request: Request):
    """pt.569 — anyone who can see a ticket waiting for approval sends the approver a fresh WhatsApp + e-mail link (and the app bell)."""
    from helpers.session_auth import current_actor
    from routes.approval_adapters import _is_test
    from routes.email_service import _is_preview_pod
    from routes.ticket_escalation import notify_approver
    actor = dict(current_actor(request) or {})
    eid = str(actor.get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Sign in first")
    t = await db.tickets.find_one({"$and": [{"ticket_id": ticket_id}, await _build_visibility_query(eid) or {}]}, {"_id": 0, "attachments": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    approver = str(t.get("pending_approval_by") or "")
    if t.get("status") != "pending_approval" or not approver:
        raise HTTPException(status_code=400, detail="This ticket is not waiting for an approval")
    if _is_preview_pod() and not await _is_test(t.get("created_by")):
        raise HTTPException(status_code=409, detail="Resending works on the live app only — a link made here would not open there")
    now = datetime.now(timezone.utc)
    ids = [str(x) for x in t.get("pending_approval_ids") or [approver]]   # pt.596 — several extra approvers: everyone still waiting
    waiting = {p["employee_id"]: p.get("name") for p in (t.get("extra_approval") or {}).get("approvers") or [] if p.get("state") == "waiting"}
    name = ", ".join(waiting.get(x) or (t.get("pending_approval_by_name") if x == approver else "") or x for x in ids)
    last = (t.get("approval_resent") or {}).get("at")
    if last and now - datetime.fromisoformat(last) < timedelta(minutes=RESEND_GAP_MIN):
        mins = int((now - datetime.fromisoformat(last)).total_seconds() // 60)
        raise HTTPException(status_code=429, detail=f"A fresh link went to {name} {f'{mins} min ago' if mins else 'just now'} — try again in a few minutes")
    rows = [r for x in ids for r in (await notify_approver({**t, "pending_approval_by": x}, x, resend=True))[:1]]
    row = next((r for r in rows if not r.get("skipped")), rows[0] if rows else {"skipped": "a QA ticket never reaches real people"})
    if row.get("skipped"):
        raise HTTPException(status_code=400, detail=f"Could not send: {row['skipped']}")
    by_name = actor.get("name") or eid
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"approval_resent": {"at": now.isoformat(), "by": eid, "by_name": by_name, "to": approver, "row": row}}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "approval_link_resent", "old_value": None, "new_value": approver,
                                         "performed_by": eid, "performed_by_name": by_name, "details": f"Fresh approval link sent to {name} by {by_name}", "created_at": now})
    how = [lbl for k, lbl in (("whatsapp", "WhatsApp"), ("email", "e-mail")) if str(row.get(k) or "").startswith(("sent", "suppressed"))]
    return {"success": True, "row": row, "message": f"Fresh approval link sent to {name} — {', '.join(how + ['app bell'])}"}


@router.post("/tickets/{ticket_id}/reject")
async def reject_ticket(ticket_id: str, rejected_by: str = "", reason: str = "", request: Request = None):
    """Store Director rejects the ticket"""
    rejected_by = _session_id(request, rejected_by)
    if not rejected_by:
        raise HTTPException(status_code=400, detail="rejected_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] != "pending_approval":
        raise HTTPException(status_code=400, detail="Ticket is not pending approval")
    
    from routes.ticket_extra_approval import on_extra_decided   # pt.595
    extra = await on_extra_decided(ticket, rejected_by, "reject", reason)
    if extra:
        return extra
    rejecter = await db.users.find_one({"employee_id": rejected_by}, {"_id": 0})
    now = datetime.now(timezone.utc)
    await _guard_decider(ticket, rejected_by, "reject")
    from routes.ticket_store_flow import mark_rejected  # pt.506 — only the approver whose turn it is (or admin)
    await mark_rejected(ticket, rejected_by, reason)
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "rejected",
            "approved_by": rejected_by,
            "approved_by_name": rejecter.get("name", rejected_by) if rejecter else rejected_by,
            "approved_at": now,
            "resolution_notes": reason,
            "updated_at": now,
            "closed_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "rejected",
        "old_value": "pending_approval",
        "new_value": "rejected",
        "performed_by": rejected_by,
        "performed_by_name": rejecter.get("name", rejected_by) if rejecter else rejected_by,
        "details": f"Ticket rejected: {reason}",
        "created_at": now
    })
    try:  # pt.507 — the person who raised it hears why (WhatsApp + in-app)
        from routes.ticket_escalation import tracker
        who = rejecter.get("name", rejected_by) if rejecter else rejected_by
        await tracker({**ticket, "status": "rejected"}, f"❌ {ticket_id} rejected by {who}", f"Your request '{ticket.get('title')}' was rejected by {who}" + (f": {reason}" if reason else "."), "ticket_rejected", whatsapp=True)
    except Exception as _te:  # noqa: BLE001
        logging.warning("[tickets] rejection tracker failed: %s", _te)
    
    return {"success": True, "message": "Ticket rejected"}

@router.post("/tickets/{ticket_id}/assign")
async def assign_ticket(ticket_id: str, assigned_to: str = "", assigned_by: str = "", request: Request = None):
    """IT Manager assigns ticket to an engineer"""
    assigned_by = _session_id(request, assigned_by)
    if not assigned_to or not assigned_by:
        raise HTTPException(status_code=400, detail="assigned_to and assigned_by are required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["approved", "assigned", "escalated"]:
        raise HTTPException(status_code=400, detail="Ticket cannot be assigned in current status")
    if request is not None:   # the app's own rule: IT Queue → Assign, or the team handling this ticket
        from helpers.permissions import verify_permission
        if not await verify_permission(assigned_by, "helpdesk_it_queue", "assign"):
            await _it_side(ticket, request)
    if ticket.get("fixed_owner") and assigned_to != ticket.get("assigned_to"):  # pt.329
        raise HTTPException(status_code=400, detail=f"Payment-mode corrections stay with {ticket.get('assigned_to_name') or 'the fixed IT owner'} — they cannot be reassigned")
    
    assignee = await db.users.find_one({"employee_id": assigned_to}, {"_id": 0})
    assigner = await db.users.find_one({"employee_id": assigned_by}, {"_id": 0})
    now = datetime.now(timezone.utc)
    
    old_assignee = ticket.get("assigned_to")
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "assigned",
            "assigned_to": assigned_to,
            "assigned_to_name": assignee.get("name", assigned_to) if assignee else assigned_to,
            "assigned_by": assigned_by,
            "assigned_at": now,
            "updated_at": now,
            "first_response_at": now if not ticket.get("first_response_at") else ticket.get("first_response_at")
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "assigned",
        "old_value": old_assignee,
        "new_value": assigned_to,
        "performed_by": assigned_by,
        "performed_by_name": assigner.get("name", assigned_by) if assigner else assigned_by,
        "details": f"Assigned to {assignee.get('name', assigned_to) if assignee else assigned_to}",
        "created_at": now
    })
    
    return {"success": True, "message": "Ticket assigned"}

@router.post("/tickets/{ticket_id}/start")
async def start_ticket(ticket_id: str, started_by: str = "", request: Request = None):
    """IT starts working on the ticket — the store is told in the app; it only goes to the store for confirmation on Finish (pt.536)."""
    started_by = _session_id(request, started_by)
    if not started_by:
        raise HTTPException(status_code=400, detail="started_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] in ("in_progress", "waiting_user") or (ticket["status"] == "escalated" and ticket.get("started_at")):
        raise HTTPException(status_code=400, detail="Work has already started on this ticket")
    if ticket["status"] not in ("open", "approved", "assigned", "escalated"):
        raise HTTPException(status_code=400, detail="This ticket cannot be started in its current status")
    
    if ticket.get("assigned_to") != started_by:
        raise HTTPException(status_code=403, detail="Only assigned engineer can start the ticket")
    
    engineer = await db.users.find_one({"employee_id": started_by}, {"_id": 0})
    name = engineer.get("name", started_by) if engineer else started_by
    now = datetime.now(timezone.utc)
    patch = {"status": "in_progress", "started_at": now, "started_by": started_by, "updated_at": now}
    if not ticket.get("first_response_at"):
        patch["first_response_at"] = now
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": patch})
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "status_changed",
        "old_value": ticket["status"],
        "new_value": "in_progress",
        "performed_by": started_by,
        "performed_by_name": name,
        "details": "Started working on ticket — store informed",
        "created_at": now
    })
    req = str(ticket.get("created_by") or "")
    if req and req != started_by:  # pt.536 — app notification only; nothing for the store to confirm yet
        try:
            from routes.ticket_escalation import _ping, _qa_to_real
            if not await _qa_to_real({**ticket, "created_by": started_by}, req):
                await _ping(req, f"Work started · {ticket_id}", f"{name} has started working on your ticket {ticket_id} — {ticket.get('title')}. You will be asked to confirm once it is finished.",
                            "", "ticket_started", ticket_id, whatsapp=False)
        except Exception as _e:  # noqa: BLE001
            logging.warning("[tickets] start notification failed: %s", _e)
    
    return {"success": True, "message": "Work started — the store has been told", "status": "in_progress"}

def fix_photos_for(ticket: dict, before_photo: str, after_photo: str) -> dict:
    """pt.594 — owner: every finished ticket carries a BEFORE and an AFTER screenshot (images already attached to this ticket)."""
    files = {a.get("attachment_id"): a for a in ticket.get("attachments") or [] if a.get("attachment_id")}
    out = {}
    for which, aid in (("before", before_photo), ("after", after_photo)):
        a = files.get(str(aid or ""))
        if not a or not str(a.get("content_type") or "").startswith("image/"):
            raise HTTPException(status_code=400, detail="Add a BEFORE and an AFTER screenshot — both are required to finish a ticket")
        out[which] = {k: a.get(k) for k in ("attachment_id", "filename", "content_type")}
    if out["before"]["attachment_id"] == out["after"]["attachment_id"]:
        raise HTTPException(status_code=400, detail="The BEFORE and AFTER screenshots must be two different pictures")
    return out


@router.post("/tickets/{ticket_id}/resolve")
async def resolve_ticket(ticket_id: str, resolved_by: str = "", resolution_notes: str = "", root_cause: str = "", before_photo: str = "", after_photo: str = "", request: Request = None):
    """IT Engineer resolves the ticket - sends to store for confirmation"""
    resolved_by = _session_id(request, resolved_by)
    if not resolved_by:
        raise HTTPException(status_code=400, detail="resolved_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["in_progress", "waiting_user", "assigned", "approved", "escalated"]:
        raise HTTPException(status_code=400, detail="Ticket cannot be resolved in current status")
    if request is not None:   # the app's own rule: the assigned engineer or the IT desk — never the person who raised it
        if resolved_by == str(ticket.get("created_by") or ""):
            raise HTTPException(status_code=403, detail="You cannot resolve a ticket you raised yourself")
        from helpers.permissions import verify_permission
        if ticket.get("assigned_to") != resolved_by and not await verify_permission(resolved_by, "helpdesk_it_queue", "assign"):
            await _it_side(ticket, request)
    if ticket.get("setup_for_pr"):  # pt.317 — setup tickets close through the sealed hand-over, and only once every item is ticked
        from routes.ticket_setup import unticked
        left = unticked(ticket)
        if left:
            raise HTTPException(status_code=400, detail=f"{left} setup checklist item{'s are' if left != 1 else ' is'} still unticked — finish the setup first")
        raise HTTPException(status_code=400, detail="Setup tickets are closed with “Hand over & resolve” so the login details reach the requester sealed")
    if ticket.get("payment_correction") and not (ticket["payment_correction"].get("corrected")):  # pt.329
        raise HTTPException(status_code=400, detail="Record the fix with “Corrected in JewelStep” on the payment-mode correction card — that closes the ticket")
    photos = fix_photos_for(ticket, before_photo, after_photo)
    return await finish_ticket(ticket, resolved_by, resolution_notes, root_cause, photos)


async def finish_ticket(ticket: dict, resolved_by: str, resolution_notes: str, root_cause: str, photos: Optional[dict], confirm: Optional[bool] = None) -> dict:
    """The finishing itself — status, activity, the requester's confirm alerts. Also for closers that carry their own proof instead of
    BEFORE / AFTER screenshots (pt.613 — a training's attendance record)."""
    ticket_id = ticket["ticket_id"]
    engineer = await db.users.find_one({"employee_id": resolved_by}, {"_id": 0})
    now = datetime.now(timezone.utc)
    
    # Check SLA settings for store confirmation requirement
    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    require_confirmation = True
    if sla_settings and sla_settings.get("config"):
        require_confirmation = sla_settings["config"].get("require_store_confirmation", True)
    if confirm is not None:
        require_confirmation = confirm
    
    # Set status based on whether store confirmation is required
    new_status = "pending_confirmation" if require_confirmation else "resolved"
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": new_status,
            "resolution_notes": resolution_notes,
            "root_cause": root_cause,
            "resolved_at": now,
            "resolved_by": resolved_by,
            "resolved_by_name": engineer.get("name", resolved_by) if engineer else resolved_by,
            "fix_photos": photos,
            "updated_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "resolved" if not require_confirmation else "sent_for_confirmation",
        "old_value": ticket["status"],
        "new_value": new_status,
        "performed_by": resolved_by,
        "performed_by_name": engineer.get("name", resolved_by) if engineer else resolved_by,
        "details": f"Resolution: {resolution_notes[:100] if resolution_notes else 'No notes'}",
        "created_at": now
    })
    
    # Send notification to store employee who raised the ticket
    if require_confirmation:
        await db.notifications.insert_one({
            "notification_id": str(uuid.uuid4()),
            "recipient_id": ticket.get("created_by"),
            "title": "Ticket Ready for Confirmation",
            "message": f"Ticket #{ticket_id} has been worked on. Tap a star on the ticket to confirm & rate the fix in one go.",
            "type": "confirmation_required",
            "reference_type": "ticket",
            "reference_id": ticket_id,
            "priority": "high",
            "is_read": False,
            "created_at": now
        })
        try:  # pt.330 — WhatsApp with one-tap confirm & rate links
            from routes.ticket_rating import notify_fix_ready
            await notify_fix_ready({**ticket, "status": new_status, "resolution_notes": resolution_notes, "resolved_by": resolved_by})
        except Exception as _we:  # noqa: BLE001
            logging.warning("[tickets] fix-ready WhatsApp failed: %s", _we)
        if not ticket.get("setup_for_pr"):
            try:  # pt.593 — e-mail to the store mailbox (copy store head) with a Confirm & rate button
                from routes.ticket_store_confirm import send_confirm_mail
                await send_confirm_mail(ticket_id, "first")
            except Exception as _me:  # noqa: BLE001
                logging.warning("[tickets] store confirmation e-mail failed: %s", _me)
    else:
        from routes.assets import close_repair_for_ticket  # pt.315 — damage-reported asset goes back to Assigned
        await close_repair_for_ticket(ticket_id, resolved_by, engineer.get("name", resolved_by) if engineer else resolved_by, "resolved")
    
    return {"success": True, "message": "Ticket sent for store confirmation" if require_confirmation else "Ticket resolved"}

@router.post("/tickets/{ticket_id}/confirm")
async def confirm_ticket(ticket_id: str, confirmed_by: str = "", feedback: str = "", rating: Optional[int] = None, request: Request = None):
    """Store employee confirms the issue is resolved (stars optional — pt.330: unrated tickets get a one-tap rating prompt)"""
    confirmed_by = _session_id(request, confirmed_by)
    if not confirmed_by:
        raise HTTPException(status_code=400, detail="confirmed_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["resolved", "pending_confirmation"]:
        raise HTTPException(status_code=400, detail="Ticket must be in pending confirmation or resolved status")
    
    if request is not None:
        await _guard_confirmer(ticket, request)
    from routes.ticket_store_confirm import guard_escalated
    await guard_escalated(ticket, confirmed_by)
    confirmer = await db.users.find_one({"employee_id": confirmed_by}, {"_id": 0})
    confirmer_name = confirmer.get("name", confirmed_by) if confirmer else confirmed_by
    return await close_confirmed(ticket, confirmed_by, confirmer_name, feedback, rating)


async def close_confirmed(ticket: dict, confirmed_by: str, confirmer_name: str, feedback: str = "", rating: Optional[int] = None, via: str = "") -> dict:
    """Shared by the app's Confirm and the store's e-mail link (pt.593): closes, stars → rating hooks, resolver told."""
    ticket_id = ticket["ticket_id"]
    rated = rating is not None and 1 <= int(rating) <= 5
    now = datetime.now(timezone.utc)
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "closed",
            "store_confirmed": True,
            "store_confirmed_at": now,
            "store_confirmed_by": confirmed_by,
            "store_feedback": feedback,
            "store_rating": int(rating) if rated else None,
            "store_confirmed_by_name": confirmer_name,
            "store_confirmed_via": via or "app",
            "closed_at": now,
            "updated_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "confirmed_and_closed",
        "old_value": ticket["status"],
        "new_value": "closed",
        "performed_by": confirmed_by,
        "performed_by_name": confirmer_name,
        "details": f"Store confirmed{' by e-mail' if via == 'email' else ''}: Issue is resolved. {f'Rating: {int(rating)}/5' if rated else 'Not rated yet'}. Feedback: {feedback[:100] if feedback else 'None'}",
        "created_at": now
    })
    
    # Notify the IT person who resolved the ticket
    resolved_by = ticket.get("resolved_by") or ticket.get("assigned_to")
    if resolved_by:
        await db.notifications.insert_one({
            "notification_id": str(uuid.uuid4()),
            "recipient_id": resolved_by,
            "title": "Ticket Closed - Confirmed by Store",
            "message": f"Ticket #{ticket_id} has been confirmed as resolved by the store. " + (f"Rating: {int(rating)}/5" if rated else "Not rated yet."),
            "type": "ticket_closed",
            "reference_type": "ticket",
            "reference_id": ticket_id,
            "priority": "normal",
            "is_read": False,
            "created_at": now
        })
    from routes.assets import close_repair_for_ticket  # pt.315 — damage-reported asset goes back to Assigned
    await close_repair_for_ticket(ticket_id, confirmed_by, confirmer_name, "closed")
    try:  # pt.330 — stars → rated_at/by + low-rating copy to Level 2; no stars → one-tap rating prompt
        from routes.ticket_rating import after_rated, prompt_rating
        fresh = {**ticket, "status": "closed", "closed_at": now, "resolved_by": ticket.get("resolved_by")}
        if rated:
            await after_rated(fresh, int(rating), feedback or "", confirmed_by, confirmer_name, tell_resolver=False)
        else:
            await prompt_rating(fresh)
    except Exception as _re:  # noqa: BLE001
        logging.warning("[tickets] rating hook failed: %s", _re)
    
    return {"success": True, "message": "Issue confirmed as resolved. Ticket closed." + (f" Rated {int(rating)}/5." if rated else "")}

@router.post("/tickets/{ticket_id}/reject-resolution")
async def reject_resolution(ticket_id: str, rejected_by: str = "", reason: str = "", request: Request = None):
    """Store employee rejects the resolution - issue not fixed"""
    rejected_by = _session_id(request, rejected_by)
    if not rejected_by:
        raise HTTPException(status_code=400, detail="rejected_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["resolved", "pending_confirmation"]:
        raise HTTPException(status_code=400, detail="Ticket must be in pending confirmation or resolved status")
    
    if request is not None:
        await _guard_confirmer(ticket, request)
    from routes.ticket_store_confirm import guard_escalated
    await guard_escalated(ticket, rejected_by)
    rejecter = await db.users.find_one({"employee_id": rejected_by}, {"_id": 0})
    return await reopen_not_fixed(ticket, rejected_by, rejecter.get("name", rejected_by) if rejecter else rejected_by, reason)


async def reopen_not_fixed(ticket: dict, rejected_by: str, rejecter_name: str, reason: str = "", via: str = "") -> dict:
    """Shared by the app's 'Not fixed' and the store's e-mail link (pt.593): back to IT, resolver told."""
    ticket_id = ticket["ticket_id"]
    now = datetime.now(timezone.utc)
    sets = {
        "status": "in_progress",  # Reopen for IT to work on again
        "store_confirmed": False,
        "resolution_rejected_at": now,
        "resolution_rejected_by": rejected_by,
        "resolution_rejection_reason": reason,
        "updated_at": now
    }
    upd = {"$set": sets}
    done = (ticket.get("payment_correction") or {}).get("corrected")
    if done:   # a payment-mode correction the store says is not right: the owner corrects it again ("Corrected in JewelStep" is open again) and the store is asked again
        sets["payment_correction.corrected"] = None
        upd["$push"] = {"payment_correction.attempts": {**done, "not_fixed": {"by": rejected_by, "by_name": rejecter_name, "at": now.isoformat(), "reason": (reason or "")[:300]}}}
    if ticket.get("item_handover"):   # pt.650 — 'not received': the hand-over record is kept in the history and IT records it again
        sets["item_handover"] = None
        upd.setdefault("$push", {})["item_handover_history"] = {**ticket["item_handover"], "not_received": {"by": rejected_by, "by_name": rejecter_name, "at": now.isoformat(), "reason": (reason or "")[:300]}}
    await db.tickets.update_one({"ticket_id": ticket_id}, upd)
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "resolution_rejected",
        "old_value": ticket["status"],
        "new_value": "in_progress",
        "performed_by": rejected_by,
        "performed_by_name": rejecter_name,
        "details": f"Store rejected resolution{' by e-mail' if via == 'email' else ''}: {reason[:200] if reason else 'Issue not fixed'}",
        "created_at": now
    })
    
    # Notify the IT person who resolved the ticket
    resolved_by = ticket.get("resolved_by") or ticket.get("assigned_to")
    if resolved_by:
        await db.notifications.insert_one({
            "notification_id": str(uuid.uuid4()),
            "recipient_id": resolved_by,
            "title": "Resolution Rejected - Issue Not Fixed",
            "message": f"Ticket #{ticket_id} resolution was rejected by store. Reason: {reason[:100] if reason else 'Issue not fixed'}. Please re-work on this ticket.",
            "type": "resolution_rejected",
            "reference_type": "ticket",
            "reference_id": ticket_id,
            "priority": "urgent",
            "is_read": False,
            "created_at": now
        })
    
    return {"success": True, "message": "Resolution rejected. Ticket reopened for further work."}

@router.post("/tickets/{ticket_id}/reopen")
async def reopen_ticket(ticket_id: str, request: Request, reopened_by: str = "", reason: str = ""):
    """pt.326 — requester / store manager / director reopens within the reopen window; trail kept, clocks restart, L1 + L2 pinged."""
    from routes.ticket_actions import do_reopen
    reopened_by = _session_id(request, reopened_by)
    if not reopened_by:
        raise HTTPException(status_code=400, detail="reopened_by is required")
    if not reason:
        try:
            reason = str(((await request.json()) or {}).get("reason") or "")
        except Exception:  # noqa: BLE001
            reason = ""
    return await do_reopen(ticket_id, reopened_by, reason)


@router.post("/tickets/{ticket_id}/reopen-legacy", include_in_schema=False)
async def reopen_ticket_legacy(ticket_id: str, reopened_by: str = "", reason: str = "", request: Request = None):
    """Store Manager reopens a resolved/closed ticket"""
    reopened_by = _session_id(request, reopened_by)
    if not reopened_by:
        raise HTTPException(status_code=400, detail="reopened_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["resolved", "closed"]:
        raise HTTPException(status_code=400, detail="Only resolved or closed tickets can be reopened")
    
    user = await db.users.find_one({"employee_id": reopened_by}, {"_id": 0})
    now = datetime.now(timezone.utc)
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "in_progress" if ticket.get("assigned_to") else "approved",
            "store_confirmed": False,
            "resolved_at": None,
            "closed_at": None,
            "updated_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "reopened",
        "old_value": ticket["status"],
        "new_value": "in_progress" if ticket.get("assigned_to") else "approved",
        "performed_by": reopened_by,
        "performed_by_name": user.get("name", reopened_by) if user else reopened_by,
        "details": f"Ticket reopened: {reason}",
        "created_at": now
    })
    
    return {"success": True, "message": "Ticket reopened"}

@router.post("/tickets/{ticket_id}/comments")
async def add_ticket_comment(ticket_id: str, comment: TicketComment, created_by: str = "", request: Request = None):
    """Add a comment to a ticket"""
    created_by = _session_id(request, created_by)
    if not created_by:
        raise HTTPException(status_code=400, detail="created_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    user = await db.users.find_one({"employee_id": created_by}, {"_id": 0})
    now = datetime.now(timezone.utc)
    
    comment_doc = {
        "comment_id": f"CMT-{str(uuid.uuid4())[:8]}",
        "ticket_id": ticket_id,
        "comment": comment.comment,
        "comment_type": "update",
        "created_by": created_by,
        "created_by_name": user.get("name", created_by) if user else created_by,
        "created_by_role": user.get("role", "") if user else "",
        "is_internal": comment.is_internal,
        "attachments": [{k: a.get(k) for k in ("attachment_id", "filename", "content_type", "size")} for a in (comment.attachments or [])   # pt.593 — only files on this ticket
                        if isinstance(a, dict) and a.get("attachment_id") in {x.get("attachment_id") for x in ticket.get("attachments") or []}][:5],
        "created_at": now
    }
    
    await db.ticket_comments.insert_one(comment_doc)
    comment_doc.pop("_id", None)
    
    # Update ticket timestamp
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {"updated_at": now}}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "commented",
        "old_value": None,
        "new_value": None,
        "performed_by": created_by,
        "performed_by_name": user.get("name", created_by) if user else created_by,
        "details": f"Added {'internal ' if comment.is_internal else ''}comment",
        "created_at": now
    })
    if not comment.is_internal:   # Service Desk — the handler's first reply to the requester stops the first-response clock
        from routes.service_desk import mark_response
        await mark_response(ticket, created_by, now)
    if ticket.get("store_flow") and not comment.is_internal:  # pt.506 — the department hears about new information by e-mail
        try:
            from routes.ticket_store_flow import on_comment
            await on_comment(ticket, comment.comment, created_by, comment_doc["created_by_name"])
        except Exception as _me:  # noqa: BLE001
            logging.warning("[tickets] store-flow comment e-mail failed: %s", _me)
    
    return {"success": True, "comment": comment_doc}

@router.get("/tickets/{ticket_id}/comments")
async def get_ticket_comments(ticket_id: str, include_internal: bool = False):
    """Get all comments for a ticket"""
    query = {"ticket_id": ticket_id}
    if not include_internal:
        query["is_internal"] = {"$ne": True}
    
    comments = await db.ticket_comments.find(query, {"_id": 0}).sort("created_at", 1).to_list(100)
    return comments

@router.get("/tickets/{ticket_id}/activity")
async def get_ticket_activity(ticket_id: str):
    """Get activity log for a ticket"""
    activity = await db.ticket_activity.find({"ticket_id": ticket_id}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return activity

# Dashboard endpoints
@router.get("/tickets/dashboard/store/{store_id}")
async def get_store_ticket_dashboard(store_id: str):
    """Get ticket dashboard for a store"""
    pipeline = [
        {"$match": {"store_id": store_id}},
        {"$group": {
            "_id": "$status",
            "count": {"$sum": 1}
        }}
    ]
    
    status_counts = {item["_id"]: item["count"] for item in await db.tickets.aggregate(pipeline).to_list(20)}
    
    # Get recent tickets
    recent = await db.tickets.find(
        {"store_id": store_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(10).to_list(10)
    
    # Get SLA breaches
    now = datetime.now(timezone.utc)
    sla_breached = await db.tickets.count_documents({
        "store_id": store_id,
        "status": {"$nin": ["closed", "resolved", "rejected"]},
        "sla_resolution_due": {"$lt": now}
    })
    
    return {
        "status_counts": status_counts,
        "total_open": sum(status_counts.get(s, 0) for s in ["open", "pending_approval", "approved", "assigned", "in_progress", "waiting_user", "escalated"]),
        "total_closed": status_counts.get("closed", 0) + status_counts.get("resolved", 0),
        "sla_breached": sla_breached,
        "recent_tickets": recent
    }

@router.get("/tickets/dashboard/it")
async def get_it_ticket_dashboard():
    """Get ticket dashboard for IT team"""
    # Status counts
    pipeline = [
        {"$group": {
            "_id": "$status",
            "count": {"$sum": 1}
        }}
    ]
    status_counts = {item["_id"]: item["count"] for item in await db.tickets.aggregate(pipeline).to_list(20)}
    
    # Priority counts for open tickets
    priority_pipeline = [
        {"$match": {"status": {"$nin": ["closed", "resolved", "rejected"]}}},
        {"$group": {
            "_id": "$priority",
            "count": {"$sum": 1}
        }}
    ]
    priority_counts = {item["_id"]: item["count"] for item in await db.tickets.aggregate(priority_pipeline).to_list(10)}
    
    # Category counts
    category_pipeline = [
        {"$match": {"status": {"$nin": ["closed", "resolved", "rejected"]}}},
        {"$group": {
            "_id": "$category",
            "count": {"$sum": 1}
        }}
    ]
    category_counts = {item["_id"]: item["count"] for item in await db.tickets.aggregate(category_pipeline).to_list(20)}
    
    # Unassigned approved tickets
    unassigned = await db.tickets.count_documents({"status": "approved", "assigned_to": None})
    
    # SLA breaches
    now = datetime.now(timezone.utc)
    sla_breached = await db.tickets.count_documents({
        "status": {"$nin": ["closed", "resolved", "rejected"]},
        "sla_resolution_due": {"$lt": now}
    })
    
    # Get critical tickets
    critical = await db.tickets.find(
        {"priority": "critical", "status": {"$nin": ["closed", "resolved", "rejected"]}},
        {"_id": 0}
    ).sort("created_at", -1).limit(10).to_list(10)
    
    return {
        "status_counts": status_counts,
        "priority_counts": priority_counts,
        "category_counts": category_counts,
        "unassigned": unassigned,
        "sla_breached": sla_breached,
        "critical_tickets": critical,
        "total_open": sum(status_counts.get(s, 0) for s in ["open", "pending_approval", "approved", "assigned", "in_progress", "waiting_user", "escalated"])
    }


@router.get("/tickets/dashboard/overview")
@cached("tickets", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def get_ticket_dashboard_overview(viewer_id: str):
    """Role-scoped helpdesk dashboard. Managers see their store/branch only,
    directors their assigned branches, owner/COO/HR/superadmin everything.
    Same response shape as /tickets/dashboard/it."""
    vis = await _build_visibility_query(viewer_id)

    def m(extra):
        if not vis:
            return extra or {}
        return {"$and": [vis, extra]} if extra else vis

    OPEN = {"status": {"$nin": ["closed", "resolved", "rejected"]}}
    status_counts = {i["_id"]: i["count"] for i in await db.tickets.aggregate([
        {"$match": m({})}, {"$group": {"_id": "$status", "count": {"$sum": 1}}}]).to_list(30)}
    priority_counts = {i["_id"]: i["count"] for i in await db.tickets.aggregate([
        {"$match": m(OPEN)}, {"$group": {"_id": "$priority", "count": {"$sum": 1}}}]).to_list(10)}
    category_counts = {i["_id"]: i["count"] for i in await db.tickets.aggregate([
        {"$match": m(OPEN)}, {"$group": {"_id": "$category", "count": {"$sum": 1}}}]).to_list(30)}
    now = datetime.now(timezone.utc)
    sla_breached = await db.tickets.count_documents(
        m({"status": {"$nin": ["closed", "resolved", "rejected"]}, "sla_resolution_due": {"$lt": now}}))
    critical = await db.tickets.find(
        m({"priority": "critical", "status": {"$nin": ["closed", "resolved", "rejected"]}}),
        {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)
    unassigned = await db.tickets.count_documents(m({"status": "approved", "assigned_to": None}))
    return {
        "status_counts": status_counts,
        "priority_counts": priority_counts,
        "category_counts": category_counts,
        "unassigned": unassigned,
        "sla_breached": sla_breached,
        "critical_tickets": critical,
        "total_open": sum(status_counts.get(s, 0) for s in ["open", "pending_approval", "approved", "assigned", "in_progress", "waiting_user", "escalated"]),
    }

@router.get("/tickets/my-tickets/{employee_id}")
async def get_my_tickets(employee_id: str, role: str = "employee"):
    """Get tickets relevant to a user — always scoped to their own tickets (created by / assigned to them).
    pt.536 — every unfinished ticket comes back (the list filters + sorts them); finished ones only the latest 50."""
    todo = await po_todo_ticket_ids(employee_id)   # + tickets whose approved purchase waits for a PO I raise
    rows = await _worklist({"$or": [{"created_by": employee_id}, {"assigned_to": employee_id}, {"looped_in.employee_id": employee_id}, {"training.loop_ids": employee_id},
                                    *([{"ticket_id": {"$in": todo}}] if todo else [])]})  # pt.538 — + tickets I was looped into · pt.612 — + training tickets I am kept in the loop on
    return _stamp_po_todo(rows, todo)

@router.get("/it-engineers")
async def get_it_engineers():
    """Get list of IT engineers"""
    # Get users with IT-related roles/designations
    engineers = await db.users.find(
        {"$or": [
            {"role": "it_engineer"},
            {"designation": {"$regex": "IT", "$options": "i"}}
        ]},
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "role": 1, "branch_id": 1}
    ).to_list(50)
    
    # Get their current workload
    for eng in engineers:
        eng["current_tickets"] = await db.tickets.count_documents({
            "assigned_to": eng["employee_id"],
            "status": {"$in": ["assigned", "in_progress", "waiting_user"]}
        })
    
    return engineers

class Base64AttachmentUpload(BaseModel):
    filename: str
    content_type: str
    base64_data: str

ALLOWED_ATTACHMENT_TYPES = [
    "image/jpeg", "image/png", "image/gif", "image/webp",
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
]


async def _save_attachment(ticket_id: str, filename: str, content_type: str, content: bytes, uploaded_by: str) -> dict:
    """pt.506 — attachments live in object storage (database fallback), not on the server disk that is wiped on every deploy."""
    from starlette.concurrency import run_in_threadpool
    from helpers.object_storage import put_object, APP_NAME
    if content_type not in ALLOWED_ATTACHMENT_TYPES:
        raise HTTPException(status_code=400, detail=f"File type {content_type} not allowed")
    att_id = f"ATT-{uuid.uuid4().hex[:8].upper()}"
    file_ext = filename.split('.')[-1] if '.' in filename else 'bin'
    path = f"{APP_NAME}/tickets/{ticket_id}/{att_id}.{file_ext}"
    stored = await run_in_threadpool(put_object, path, content, content_type)
    if not stored:
        raise HTTPException(status_code=503, detail="File storage is unavailable — please try again in a minute")
    att_record = {"attachment_id": att_id, "filename": filename, "storage_path": path, "content_type": content_type, "size": len(content),
                  "uploaded_by": uploaded_by, "uploaded_at": datetime.now(timezone.utc).isoformat()}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$push": {"attachments": att_record}})
    await db.ticket_activity.insert_one({"log_id": f"LOG-{uuid.uuid4().hex[:8].upper()}", "ticket_id": ticket_id, "action": "attachment_added",
                                         "details": f"Attached file: {filename}", "performed_by": uploaded_by, "created_at": datetime.now(timezone.utc).isoformat()})
    return {"success": True, "message": "Attachment uploaded successfully",
            "attachment": {k: att_record[k] for k in ("attachment_id", "filename", "content_type", "size")}}


@router.post("/tickets/{ticket_id}/attachments/base64")
async def upload_ticket_attachment_base64(
    ticket_id: str,
    uploaded_by: str,
    attachment: Base64AttachmentUpload,
    request: Request,
):
    """Upload an attachment to a ticket using base64 encoding (for web compatibility)"""
    from helpers.session_auth import current_actor
    uploaded_by = str(current_actor(request).get("employee_id") or uploaded_by)  # pt.506 — the signed-in person, not the query string
    if not await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Ticket not found")
    try:
        base64_data = attachment.base64_data
        if ',' in base64_data:
            base64_data = base64_data.split(',')[1]
        content = base64.b64decode(base64_data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid base64 data: {str(e)}")
    return await _save_attachment(ticket_id, attachment.filename, attachment.content_type, content, uploaded_by)


@router.post("/tickets/{ticket_id}/attachments")
async def upload_ticket_attachment(
    ticket_id: str,
    uploaded_by: str,
    request: Request,
    file: UploadFile = File(...)
):
    """Upload an attachment to a ticket"""
    from helpers.session_auth import current_actor
    uploaded_by = str(current_actor(request).get("employee_id") or uploaded_by)
    if not await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Ticket not found")
    return await _save_attachment(ticket_id, file.filename, file.content_type, await file.read(), uploaded_by)


@router.get("/tickets/{ticket_id}/attachments/{attachment_id}")
async def get_ticket_attachment(ticket_id: str, attachment_id: str, download: bool = False):
    """Open a ticket attachment in the browser (inline) — ?download=1 saves it instead."""
    ticket = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 1})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    attachment = next((a for a in (ticket.get("attachments") or []) if a.get("attachment_id") == attachment_id), None)
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")
    content = None
    if attachment.get("storage_path"):
        from starlette.concurrency import run_in_threadpool
        from helpers.object_storage import get_object
        got = await run_in_threadpool(get_object, attachment["storage_path"])
        content = got[0] if got else None
    elif attachment.get("file_path") and Path(attachment["file_path"]).exists():
        content = Path(attachment["file_path"]).read_bytes()
    from urllib.parse import quote
    from html import escape
    from starlette.responses import HTMLResponse, Response
    if content is None:  # opened in a browser tab — a readable page, not JSON
        return HTMLResponse(status_code=404, content=f"<html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>File not available</title></head><body style='font-family:Arial,sans-serif;padding:32px;color:#1E293B'><h2 style='color:#C04365'>This file is no longer available</h2><p>{escape(attachment.get('filename') or 'The file')} was saved before the storage fix and was lost when the server restarted.</p><p>Please attach it again on ticket {escape(ticket_id)}.</p></body></html>")
    # Only pictures and PDFs open in the tab; every other file is handed over as a download and never run by the browser.
    ctype = str(attachment.get("content_type") or "").split(";")[0].strip().lower()
    safe = ctype in _INLINE_ATTACHMENT_TYPES
    disp = "inline" if safe and not download else "attachment"
    return Response(content=content, media_type=ctype if safe else "application/octet-stream",
                    headers={"Content-Disposition": f"{disp}; filename*=UTF-8''{quote(attachment['filename'])}", "Cache-Control": "private, max-age=300",
                             "X-Content-Type-Options": "nosniff"})


# ============ Sales Targets API ============
