"""pt.516 — "Who made the most mistakes": mistake-type helpdesk tickets (JewelStep data issue, payment-mode correction, VAT /
invoice corrections — or any type flagged `mistake`) grouped by the staff member picked on the ticket, most first.
007 and admins see everyone; a store director sees the stores he heads; a store manager his store; any other leader the
people who report to him (users.manager_id)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query, Request

from database import db
from helpers.branch_scope import normalize_branch

router = APIRouter(prefix="/api/helpdesk", tags=["Helpdesk mistakes report"])
SKIP_STATUS = ["rejected", "cancelled"]


async def mistake_types() -> dict:
    from routes.tickets import get_categories_from_db, type_flags
    return {t["code"]: t.get("name") or t["code"] for c in (await get_categories_from_db()).values() for t in c.get("types") or [] if type_flags(t)["mistake"]}


async def _scope(actor: dict) -> dict:
    from routes.ticket_approval_speed import scope_for
    sc = await scope_for(actor)
    if sc:
        return sc
    eid = str(actor.get("employee_id") or "")
    team = [u["employee_id"] async for u in db.users.find({"manager_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})]
    if not team:
        raise HTTPException(status_code=403, detail="The mistakes report is for managers, store directors, 007 and admins")
    return {"all": False, "as": "team", "stores": [], "team": team}


@router.get("/mistakes-report/access")
async def mistakes_access(request: Request):
    """Whether the signed-in user may open the report (drives the Helpdesk entry)."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    try:
        sc = await _scope(actor)
    except HTTPException:
        return {"allowed": False}
    return {"allowed": True, "as": sc["as"], "all": sc["all"], "stores": sc.get("stores") or []}


@router.get("/mistakes-report")
async def mistakes_report(request: Request, days: int = Query(30, ge=1, le=366), store: str = "", type_code: str = ""):
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    sc = await _scope(actor)
    types = await mistake_types()
    codes = [type_code] if type_code in types else list(types)
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    team = set(sc.get("team") or [])
    want_store = normalize_branch(store) if store else ""
    people, stores_seen, unassigned = {}, set(), 0
    proj = {"_id": 0, "ticket_id": 1, "title": 1, "type_code": 1, "type_name": 1, "status": 1, "store_id": 1, "store_name": 1, "created_at": 1,
            "created_by": 1, "created_by_name": 1, "for_employee": 1, "payment_correction.amount": 1}
    async for t in db.tickets.find({"type_code": {"$in": codes}, "created_at": {"$gte": since}, "status": {"$nin": SKIP_STATUS}}, proj).sort("created_at", -1):
        fe = t.get("for_employee") or {}
        who = str(fe.get("employee_id") or (t.get("created_by") if t.get("type_code") == "ITH017" else "") or "")
        st = normalize_branch(fe.get("store_id") or t.get("store_id") or "")
        if not sc["all"] and (who not in team if sc["as"] == "team" else st not in sc["stores"]):
            continue
        stores_seen.add(st)
        if want_store and st != want_store:
            continue
        if not who:
            unassigned += 1
            continue
        p = people.setdefault(who, {"employee_id": who, "name": fe.get("name") if fe.get("employee_id") else t.get("created_by_name"), "designation": fe.get("designation") or "",
                                    "store": st, "count": 0, "amount": 0.0, "by_type": {}, "last_at": None, "tickets": []})
        p["count"] += 1
        p["amount"] = round(p["amount"] + float((t.get("payment_correction") or {}).get("amount") or 0), 2)
        p["by_type"][t["type_code"]] = p["by_type"].get(t["type_code"], 0) + 1
        at = t["created_at"] if isinstance(t["created_at"], datetime) else None
        iso = (at if at and at.tzinfo else (at.replace(tzinfo=timezone.utc) if at else None))
        p["last_at"] = p["last_at"] or (iso.isoformat() if iso else None)
        if len(p["tickets"]) < 20:
            p["tickets"].append({"ticket_id": t["ticket_id"], "type_name": t.get("type_name"), "title": t.get("title"), "status": t.get("status"),
                                 "at": iso.isoformat() if iso else None, "raised_by": t.get("created_by_name")})
    rows = sorted(people.values(), key=lambda r: (-r["count"], -r["amount"], r["name"] or ""))
    from routes.mistake_fines import fine_status_for   # pt.595 — warnings used / fines this month per person
    fs = await fine_status_for({r["employee_id"] for r in rows})
    for i, r in enumerate(rows, 1):
        r["fines"] = fs.get(r["employee_id"])
        r["rank"] = i
        r["by_type"] = [{"code": c, "name": types.get(c, c), "count": n} for c, n in sorted(r["by_type"].items(), key=lambda kv: -kv[1])]
    return {"days": days, "since": since.isoformat(), "scope": {"as": sc["as"], "all": sc["all"], "stores": sc.get("stores") or []},
            "types": [{"code": c, "name": n} for c, n in types.items()], "stores": sorted(s for s in stores_seen if s),
            "total": sum(r["count"] for r in rows), "people": len(rows), "unassigned": unassigned, "rows": rows}
