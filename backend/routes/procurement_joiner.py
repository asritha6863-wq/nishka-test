"""pt.329 — New Joiner Kit: one tap builds the purchase request (laptop · phone · software…) a designation needs,
from the role access profiles (Settings → Setup steps per item · role access profiles → Kit items)."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from database import db

router = APIRouter(prefix="/api/procurement/joiner-kit", tags=["Procurement"])


def _actor(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return actor


def _parse_date(s: Optional[str]) -> Optional[str]:
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise HTTPException(status_code=400, detail="Start date must be DD/MM/YYYY")


async def clean_joiner(raw: dict) -> Optional[dict]:
    """Normalise {employee_id?, name, designation, start_date?}; an existing ID fills name / designation from the staff record."""
    if not isinstance(raw, dict):
        return None
    eid = str(raw.get("employee_id") or "").strip()
    name, desig = str(raw.get("name") or "").strip()[:80], str(raw.get("designation") or "").strip()[:80]
    if eid:
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "designation": 1, "branch_id": 1, "department": 1})
        if not u:
            raise HTTPException(status_code=400, detail=f"Employee {eid} not found")
        name, desig = name or (u.get("name") or ""), desig or (u.get("designation") or "")
    if not name and not eid:
        return None
    if not desig:
        raise HTTPException(status_code=400, detail="New joiner: designation is required (it picks the kit)")
    sd = _parse_date(raw.get("start_date"))
    return {"employee_id": eid or None, "name": name, "designation": desig, "start_date": sd, "start_date_ddmm": datetime.strptime(sd, "%Y-%m-%d").strftime("%d/%m/%Y") if sd else None}


def _norm(s) -> str:
    return " ".join(str(s or "").lower().replace("-", " ").replace("_", " ").split())


async def profile_for(designation: str, role: str = "") -> Optional[dict]:
    from routes.ticket_setup import match_profiles, setup_extras
    extras = await setup_extras()
    hits = match_profiles({"designation": designation, "role": role}, extras["role_profiles"])
    return hits[0] if hits else None


async def kit_lines(profile: Optional[dict]) -> list:
    kit = (profile or {}).get("kit") or []
    if not kit:
        return []
    items = {i["item_id"]: i async for i in db.proc_items.find({"item_id": {"$in": [str(k.get("item_id")) for k in kit]}}, {"_id": 0})}
    out = []
    for k in kit:
        it = items.get(str(k.get("item_id")))
        if it:
            out.append({"item_id": it["item_id"], "description": it.get("name") or "", "qty": float(k.get("qty") or 1), "unit": it.get("unit") or "pcs",
                        "est_unit_price": float(it.get("default_price") or 0), "category": it.get("category")})
    return out


@router.get("/people")
async def people(request: Request, q: str = ""):
    """Active staff matching a name / ID — to pick an existing joiner."""
    _actor(request)
    q = (q or "").strip()
    if len(q) < 2:
        return {"people": []}
    rx = {"$regex": q.replace("(", "\\(").replace(")", "\\)"), "$options": "i"}
    rows = await db.users.find({"is_active": {"$ne": False}, "$or": [{"name": rx}, {"employee_id": rx}]}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "department": 1}).sort("name", 1).to_list(20)
    return {"people": rows}


@router.get("")
async def joiner_kit(request: Request, employee_id: str = "", designation: str = "", name: str = ""):
    """The kit for a joiner: lines (catalogue items × qty), the access steps IT will do, and which designations have kits."""
    _actor(request)
    from routes.ticket_setup import setup_extras
    extras = await setup_extras()
    joiner = await clean_joiner({"employee_id": employee_id, "designation": designation, "name": name}) if (employee_id or designation) else None
    prof = await profile_for(joiner["designation"]) if joiner else None
    lines = await kit_lines(prof)
    cats = [l["category"] for l in lines if l.get("category")]
    cat_id = max(set(cats), key=cats.count) if cats else "it"
    with_kits = sorted({d for p in extras["role_profiles"] if p.get("kit") for d in (p.get("designations") or [])})
    all_desigs = sorted({str(d).strip() for d in await db.users.distinct("designation", {"is_active": {"$ne": False}}) if d and str(d).strip()})
    return {"joiner": joiner, "profile": {"profile_id": prof["profile_id"], "name": prof["name"], "steps": prof.get("steps") or [], "kit": prof.get("kit") or []} if prof else None,
            "lines": lines, "category_id": cat_id, "est_total": round(sum(l["qty"] * l["est_unit_price"] for l in lines), 2),
            "designations_with_kits": with_kits, "designations": all_desigs,
            "title": (f"New joiner kit — {joiner['designation']} — {joiner['name']}" + (f" (starts {joiner['start_date_ddmm']})" if joiner.get("start_date_ddmm") else "")) if joiner else None}
