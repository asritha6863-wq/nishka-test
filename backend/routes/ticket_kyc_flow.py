"""pt.516 — Customer details (KYC) data request: any Marketing staff → Marketing manager (Keerthi 064) → Marketing director
(Nithin 005) → Owner (Javeed 007) → IT (the IT & Hardware Level 1, Mansoor 019).
Reuses the store-ticket chain (`store_flow` on the ticket, kind "kyc"): same approve / reject turn checks, one-tap links,
arrival e-mail to IT and day-3 / day-5 escalations. Someone in the chain who raises it starts after their own step.
QA test accounts get the QA chain (9011 → 9012 → 9001) so no real person is ever asked."""
import re
from datetime import datetime
from typing import Optional, Tuple

from fastapi import HTTPException

from database import db
from helpers.date_format import fmt_date

KYC_CODE = "ITH019"
KYC_TYPE = {"code": KYC_CODE, "name": "Customer details (KYC) data request — Marketing", "priority": "medium", "sla_hours": 48, "structured": "kyc_request"}
CHAIN = [("marketing_manager", "Marketing manager", "064"), ("marketing_director", "Marketing director", "005"), ("owner", "Owner", "007")]
QA_CHAIN = [("marketing_manager", "Marketing manager", "9011"), ("marketing_director", "Marketing director", "9012"), ("owner", "Owner", "9001")]
FIELDS = {"name": "Customer name", "mobile": "Mobile number", "email": "E-mail", "dob": "Date of birth", "anniversary": "Anniversary",
          "nationality": "Nationality", "purchases": "Purchase history", "scheme": "Scheme membership"}


def is_marketing(u: dict) -> bool:
    return "MARKETING" in str(u.get("department") or "").upper()


async def kyc_plan(creator: dict) -> dict:
    from helpers.session_auth import actor_rank
    from routes.ticket_store_flow import _names, get_settings
    test = bool(creator.get("is_test_account"))
    chain = QA_CHAIN if test else CHAIN
    ids = [c[2] for c in chain]
    cid = str(creator.get("employee_id"))
    if not (is_marketing(creator) or test or cid in ids or actor_rank(creator) >= 1000):
        raise HTTPException(status_code=403, detail="Customer details (KYC) requests are raised by the Marketing team")
    start = ids.index(cid) + 1 if cid in ids else 0
    names = {u["employee_id"]: u.get("name") or u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1})}
    steps = [{"role": role, "label": label, "employee_id": eid, "name": names[eid], "state": "waiting", "at": None, "by": None, "by_name": None, "note": None}
             for role, label, eid in chain[start:] if eid in names]
    first = [str(x) for x in (await get_settings())["arrival_ids"].get("it_hardware") or []]
    return {"kind": "kyc", "steps": steps, "current": 0 if steps else None, "direct": not steps, "raised_by_role": "marketing", "test": test,
            "dept_at": None, "emails": [], "first": {"ids": first, "names": await _names(first)}}


def _iso(v: Optional[str], what: str) -> Optional[str]:
    v = str(v or "").strip()
    if not v:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    raise HTTPException(status_code=400, detail=f"{what}: use DD/MM/YYYY")


def kyc_text(raw: Optional[dict], creator: dict) -> Tuple[str, str, dict]:
    """Validate the structured form → (title, description, stored details)."""
    raw = raw or {}
    purpose = re.sub(r"\s+", " ", str(raw.get("purpose") or "")).strip()
    if len(purpose) < 5:
        raise HTTPException(status_code=400, detail="Say what the customer details are needed for (purpose)")
    fields = [f for f in dict.fromkeys(str(x) for x in raw.get("fields") or []) if f in FIELDS]
    if not fields:
        raise HTTPException(status_code=400, detail="Pick at least one customer detail (name, mobile, e-mail …)")
    stores = sorted({str(s).strip().upper() for s in raw.get("stores") or [] if str(s).strip()})
    d_from, d_to, need = _iso(raw.get("date_from"), "From date"), _iso(raw.get("date_to"), "To date"), _iso(raw.get("needed_by"), "Needed by")
    if d_from and d_to and d_from > d_to:
        raise HTTPException(status_code=400, detail="The From date is after the To date")
    details = {"purpose": purpose[:300], "fields": fields, "field_labels": [FIELDS[f] for f in fields], "stores": stores, "date_from": d_from, "date_to": d_to, "needed_by": need}
    period = f"{fmt_date(d_from) if d_from else 'start'} → {fmt_date(d_to) if d_to else 'today'}" if (d_from or d_to) else "all time"
    desc = (f"Customer details requested by {creator.get('name') or creator.get('employee_id')} (Marketing).\n"
            f"Purpose: {details['purpose']}\nDetails needed: {', '.join(details['field_labels'])}\n"
            f"Stores: {', '.join(stores) if stores else 'All stores'}\nCustomers who bought: {period}"
            + (f"\nNeeded by: {fmt_date(need)}" if need else ""))
    return f"Customer details request — {purpose[:70]}", desc, details
