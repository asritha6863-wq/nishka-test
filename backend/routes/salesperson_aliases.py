"""Salesperson → Employee linking (aliases).

Sales uploads often use short / misspelt / initialled names ("NITHYALAKSHMI M",
"DIVIYA KODA") that don't exactly match the employee list. The Target-vs-Actual
view and the PDF/Excel reports show "<code> — <name>" only when a name resolves
to an employee. This module lets an admin manually link the leftover names once.
The mapping is consumed by `helpers.salesperson_match.resolve_salesperson_codes`.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Body

from database import db
from helpers.salesperson_match import (
    resolve_salesperson_codes,
    normalize_person_name,
    ALIAS_COL,
)

router = APIRouter(prefix="/api", tags=["Salesperson Aliases"])


def _tokens(s: str) -> set:
    return set(normalize_person_name(s).split())


@router.get("/salesperson-aliases")
async def list_salesperson_aliases():
    """Return existing aliases, the still-unmatched sales names (with a best
    suggestion), and the employee directory for the dropdown."""
    # Employee directory — ACTIVE staff only (v213.165). Resigned/deactivated
    # employees (is_active:False) must NOT appear in the picker or be offered as
    # suggestions, so new links can't be made to someone who has left.
    employees = []
    emp_tokens = []
    active_ids = set()
    async for u in db["users"].find(
        {"name": {"$ne": None}, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1}
    ):
        eid, nm = u.get("employee_id"), u.get("name")
        if not eid or not nm:
            continue
        active_ids.add(str(eid))
        employees.append({"employee_id": eid, "name": nm, "branch_id": u.get("branch_id")})
        emp_tokens.append((eid, nm, _tokens(nm)))
    employees.sort(key=lambda e: str(e["name"]))

    # Distinct salesperson names seen in sales data
    raw_names = await db["sales_invoices"].distinct("sales_person")
    sales_names = sorted({str(n).strip() for n in raw_names if n and str(n).strip()})

    resolved = await resolve_salesperson_codes(db, sales_names)

    # Existing manual aliases — HIDE links to resigned employees from the list
    # (v213.166, user-requested) while KEEPING the docs in the DB so historical
    # report attribution still resolves. `hidden_resigned` tells the admin how
    # many were suppressed.
    aliases = []
    hidden_resigned = []
    async for a in db[ALIAS_COL].find({}, {"_id": 0}):
        if str(a.get("employee_id")) not in active_ids:
            a["employee_active"] = False
            hidden_resigned.append(a)
            continue
        a["employee_active"] = True
        aliases.append(a)
    aliases.sort(key=lambda a: str(a.get("sales_name", "")))
    hidden_resigned.sort(key=lambda a: str(a.get("sales_name", "")))

    # Unmatched = sales names with no confident resolution. Add a suggestion.
    unmatched = []
    for sp in sales_names:
        if sp in resolved and resolved[sp].get("code"):
            continue
        sp_t = _tokens(sp)
        best, best_ov = None, 0
        for eid, nm, toks in emp_tokens:
            ov = len(sp_t & toks)
            if ov > best_ov:
                best_ov, best = ov, {"employee_id": eid, "name": nm}
        unmatched.append({"sales_name": sp, "suggestion": best if best_ov > 0 else None})

    return {
        "aliases": aliases,
        "resigned_aliases": hidden_resigned,
        "unmatched": unmatched,
        "employees": employees,
        "summary": {
            "total_sales_names": len(sales_names),
            "matched": sum(1 for sp in sales_names if sp in resolved and resolved[sp].get("code")),
            "unmatched": len(unmatched),
            "manual_aliases": len(aliases),
            "hidden_resigned": len(hidden_resigned),
        },
    }


@router.post("/salesperson-aliases")
async def set_salesperson_alias(payload: dict = Body(...)):
    """Create/update a manual mapping: sales_name → employee_id."""
    sales_name = (payload.get("sales_name") or "").strip()
    employee_id = (payload.get("employee_id") or "").strip()
    if not sales_name or not employee_id:
        raise HTTPException(status_code=400, detail="sales_name and employee_id are required")

    emp = await db["users"].find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "branch_id": 1})
    if not emp:
        raise HTTPException(status_code=404, detail=f"Employee {employee_id} not found")

    key = normalize_person_name(sales_name)
    doc = {
        "sales_name": sales_name,
        "sales_name_norm": key,
        "employee_id": employee_id,
        "employee_name": emp.get("name"),
        "branch_id": emp.get("branch_id"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await db[ALIAS_COL].update_one(
        {"sales_name_norm": key}, {"$set": doc}, upsert=True
    )
    return {"success": True, "alias": doc}


@router.delete("/salesperson-aliases")
async def delete_salesperson_alias(sales_name: str):
    key = normalize_person_name(sales_name)
    res = await db[ALIAS_COL].delete_one({"sales_name_norm": key})
    return {"success": True, "deleted": res.deleted_count}
