"""pt.251 — Unassigned sales fix-up: list sale/return rows saved with
sales_person = UNASSIGNED (blank salesperson in the upload) and re-assign
them to the right employee in one tap. Rows keep `reassigned_from` for audit."""
import logging
from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Body, HTTPException, Query, Request

from database import db
from helpers.audit import log_audit
from helpers.branch_scope import get_user_allowed_branches, normalize_branch
from helpers.salesperson_match import normalize_person_name

router = APIRouter(prefix="/api/sales/unassigned", tags=["Unassigned Sales"])
logger = logging.getLogger(__name__)
SALES = "sales_invoices"
UNASSIGNED = "UNASSIGNED"
DIRECTOR_ROLES = {"director", "cluster_director", "zonal_director"}
_PROJ = {"_id": 1, "invoice_no": 1, "date": 1, "branch": 1, "product": 1, "category": 1, "article_type": 1,
         "net_amount": 1, "sales_amount": 1, "pcs": 1, "is_return": 1, "upload_batch_id": 1, "ledger_name": 1, "barcode": 1}


async def _scope(request: Request) -> tuple:
    """(actor, allowed_branches) — None = every branch. 403 when not allowed."""
    from helpers.session_auth import actor_rank
    actor = getattr(request.state, "auth_user", None) or {}
    eid = actor.get("employee_id") or ""
    role = (actor.get("role") or "").lower()
    if actor_rank(actor) >= 1000 or role == "hr":
        return actor, None
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "department": 1}) or {}
    dept = (u.get("department") or "").strip().upper()
    if "FINANCE" in dept:
        from helpers.org import get_department_head
        if await get_department_head(dept) == eid:
            return actor, None
    if role in DIRECTOR_ROLES:
        allowed = await get_user_allowed_branches(db, eid)
        if allowed:
            return actor, allowed
    raise HTTPException(status_code=403, detail="Only admins, HR, the Finance HOD or a store director (own branches) can fix unassigned sales")


def _in_scope(row: dict, allowed: Optional[list]) -> bool:
    return allowed is None or normalize_branch(row.get("branch")) in set(allowed)


def _oid(v: str):
    return ObjectId(v) if ObjectId.is_valid(v) else v


def _serialize(r: dict) -> dict:
    return {"id": str(r["_id"]), "invoice_no": r.get("invoice_no"), "date": r.get("date"), "branch": r.get("branch"),
            "product": r.get("product"), "category": r.get("category"), "article_type": r.get("article_type"),
            "net_amount": round(float(r.get("net_amount") or 0), 2), "pcs": r.get("pcs"), "is_return": bool(r.get("is_return")),
            "upload_batch_id": r.get("upload_batch_id"), "ledger_name": r.get("ledger_name"), "barcode": r.get("barcode")}


@router.get("")
async def list_unassigned(request: Request, branch: str = Query(""), month: str = Query(""), batch_id: str = Query(""), limit: int = Query(300, ge=1, le=2000)):
    actor, allowed = await _scope(request)
    q: dict = {"sales_person": UNASSIGNED}
    if batch_id.strip():
        q["upload_batch_id"] = batch_id.strip()
    rows = [r async for r in db[SALES].find(q, _PROJ).sort([("date", -1), ("invoice_no", 1)]).limit(5000)]
    rows = [r for r in rows if _in_scope(r, allowed)]
    groups: dict = {}
    for r in rows:
        k = (r.get("branch") or "?", (r.get("date") or "")[:7])
        g = groups.setdefault(k, {"branch": k[0], "month": k[1], "count": 0, "net": 0.0})
        g["count"] += 1
        g["net"] += float(r.get("net_amount") or 0)
    if branch.strip():
        rows = [r for r in rows if normalize_branch(r.get("branch")) == normalize_branch(branch)]
    if month.strip():
        rows = [r for r in rows if (r.get("date") or "").startswith(month.strip())]
    return {"rows": [_serialize(r) for r in rows[:limit]], "total": len(rows),
            "groups": sorted([{**g, "net": round(g["net"], 2)} for g in groups.values()], key=lambda g: (g["month"], g["branch"]), reverse=True),
            "allowed_branches": allowed, "can_assign": True}


async def _canonical_sales_name(eid: str, name: str) -> str:
    alias = await db.salesperson_aliases.find_one({"employee_id": eid}, {"_id": 0, "sales_name": 1})
    return normalize_person_name((alias or {}).get("sales_name") or name)


@router.post("/assign")
async def assign_unassigned(request: Request, body: dict = Body(...)):
    actor, allowed = await _scope(request)
    eid = str(body.get("assign_to") or "").strip()
    ids = [str(x) for x in (body.get("ids") or []) if x]
    invoice_nos = [str(x) for x in (body.get("invoice_nos") or []) if x]
    if not eid or not (ids or invoice_nos):
        raise HTTPException(status_code=400, detail="assign_to and ids or invoice_nos are required")
    user = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "is_active": 1})
    if not user:
        raise HTTPException(status_code=404, detail="Employee not found")
    ors = []
    if ids:
        ors.append({"_id": {"$in": [_oid(i) for i in ids]}})
    if invoice_nos:
        ors.append({"invoice_no": {"$in": invoice_nos}})
    q = {"sales_person": UNASSIGNED, "$or": ors}
    rows = [r async for r in db[SALES].find(q, _PROJ)]
    rows = [r for r in rows if _in_scope(r, allowed)]
    if not rows:
        raise HTTPException(status_code=404, detail="No unassigned rows matched (already fixed, or outside your branches)")
    sp_name = await _canonical_sales_name(eid, user.get("name") or eid)
    now = datetime.now(timezone.utc).isoformat()
    res = await db[SALES].update_many({"_id": {"$in": [r["_id"] for r in rows]}, "sales_person": UNASSIGNED}, {"$set": {
        "sales_person": sp_name, "reassigned_from": UNASSIGNED, "reassigned_to_employee_id": eid,
        "reassigned_by": actor.get("employee_id"), "reassigned_at": now}})
    _invalidate_caches()
    invs = sorted({r.get("invoice_no") for r in rows if r.get("invoice_no")})
    net = round(sum(float(r.get("net_amount") or 0) for r in rows), 2)
    await log_audit(employee_id=actor.get("employee_id", ""), action="unassigned_sales_reassigned",
                    details=f"{res.modified_count} UNASSIGNED row(s) → {user.get('name')} ({eid}) as '{sp_name}' · AED {net:,.2f} · invoices {', '.join(invs[:8])}{'…' if len(invs) > 8 else ''}")
    return {"success": True, "updated": res.modified_count, "sales_person": sp_name, "employee_id": eid, "employee_name": user.get("name"), "invoices": invs, "net_amount": net}


def _invalidate_caches():
    try:
        from routes.sales_dashboard.dashboard import invalidate_dashboard_cache
        invalidate_dashboard_cache()
        from routes.sales_dashboard.targets import clear_performance_review_cache
        clear_performance_review_cache()
    except Exception as e:
        logger.warning(f"[unassigned] cache invalidation failed: {e}")
