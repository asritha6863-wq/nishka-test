"""pt.508 — Approval Speed (Helpdesk): how long store tickets wait at the store manager and store director steps, slowest first.
Admins + Javeed (007) see every store; a director sees the stores he heads (Branch Management director, or assigned branches
for cluster / zonal directors); a store manager sees his own store. Period 7 / 30 / 90 days (by ticket creation)."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from database import db
from helpers.branch_scope import normalize_branch

router = APIRouter(prefix="/api/helpdesk", tags=["Helpdesk approval speed"])
DIRECTOR_ROLES = {"director", "cluster_director", "zonal_director"}


def _utc(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


async def scope_for(actor: dict) -> Optional[dict]:
    """{'all': True} · {'stores': [...], 'as': 'director'|'manager'} · None (no access)."""
    from helpers.session_auth import actor_rank
    eid = str(actor.get("employee_id") or "")
    if actor_rank(actor) >= 1000 or eid == "007":
        return {"all": True, "as": "admin", "stores": []}
    role = (actor.get("role") or "").lower()
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "branch_id": 1, "assigned_branches": 1}) or {}
    led = {normalize_branch(b["branch_id"]) async for b in db.branches.find({"director_id": eid}, {"_id": 0, "branch_id": 1})}
    if role in DIRECTOR_ROLES:
        led |= {normalize_branch(x) for x in [u.get("branch_id"), *(u.get("assigned_branches") or [])] if x}
    if led - {"HO", ""}:
        return {"all": False, "as": "director", "stores": sorted(led - {"HO", ""})}
    managed = {normalize_branch(b["branch_id"]) async for b in db.branches.find({"manager_id": eid}, {"_id": 0, "branch_id": 1})}
    if role == "manager" and u.get("branch_id"):
        managed.add(normalize_branch(u["branch_id"]))
    managed -= {"HO", ""}
    return {"all": False, "as": "manager", "stores": sorted(managed)} if managed else None


async def board_scope(actor: dict, key: str) -> Optional[dict]:
    """pt.628 — the Permission Center line decides who opens the board; their own stores decide what it shows. A person ticked
    without stores of their own sees their own store (head office: every store)."""
    from helpers.module_gate import module_on
    eid = str(actor.get("employee_id") or "")
    if not await module_on(eid, key):
        return None
    sc = await scope_for(actor)
    if sc:
        return sc
    if key == "mistakes_report":
        team = [u["employee_id"] async for u in db.users.find({"manager_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})]
        if team:
            return {"all": False, "as": "team", "stores": [], "team": team}
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "branch_id": 1}) or {}
    store = normalize_branch(u.get("branch_id") or "")
    return {"all": False, "as": "manager", "stores": [store]} if store and store != "HO" else {"all": True, "as": "admin", "stores": []}


@router.get("/boards-access")
async def boards_access(request: Request):
    """Which helpdesk boards the signed-in person may open (drives the entries in the app's Helpdesk)."""
    from helpers.module_gate import module_on
    from helpers.session_auth import current_actor
    eid = str((current_actor(request) or {}).get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    from routes.ticket_workload import can_view   # pt.639 — open tickets per person: HR / admins and each department's Level 1, 2 and 3
    return {**{k: await module_on(eid, k) for k in ("escalation_board", "mistakes_report", "approval_speed")}, "workload": await can_view(request)}


def _step_waits(t: dict, now: datetime) -> dict:
    """Hours each step waited (still waiting → until now)."""
    created = _utc(t.get("created_at")) or now
    out, start = {}, created
    sf = t.get("store_flow") or {}
    for i, st in enumerate(sf.get("steps") or []):
        at = _utc(st.get("at"))
        waiting = st.get("state") == "waiting" and sf.get("current") == i and t.get("status") == "pending_approval"
        if st.get("state") == "waiting" and not waiting:
            break  # the chain stopped before this step (rejected / cancelled)
        end = at if at else now
        out[st.get("role") or f"step{i}"] = {"name": st.get("name"), "state": "waiting" if waiting else st.get("state"), "hours": round(max(0.0, (end - start).total_seconds() / 3600), 1)}
        start = end
    return out


def _avg(xs: list) -> Optional[float]:
    return round(sum(xs) / len(xs), 1) if xs else None


@router.get("/approval-speed")
async def approval_speed(request: Request, days: int = Query(30)):
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if days not in (7, 30, 90):
        raise HTTPException(status_code=400, detail="Period must be 7, 30 or 90 days")
    sc = await board_scope(actor, "approval_speed")
    if not sc:
        raise HTTPException(status_code=403, detail="Approval speed is for store managers, directors and admins — the admin can tick it for others in the Permission Center")
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    q = {"store_flow.steps.0": {"$exists": True}, "store_flow.kind": {"$ne": "kyc"}, "created_at": {"$gte": since}}
    stores, rows = {}, []
    async for t in db.tickets.find(q, {"_id": 0, "ticket_id": 1, "title": 1, "store_id": 1, "store_name": 1, "created_by_name": 1, "created_at": 1, "status": 1,
                                       "type_name": 1, "store_flow": 1}):
        store = normalize_branch(t.get("store_id") or "")
        if not sc["all"] and store not in sc["stores"]:
            continue
        w = _step_waits(t, now)
        m, d = w.get("manager"), w.get("director")
        total = round(sum(x["hours"] for x in w.values()), 1)
        waiting = next((k for k, x in w.items() if x["state"] == "waiting"), None)
        rows.append({"ticket_id": t["ticket_id"], "title": t.get("title"), "store": store, "type_name": t.get("type_name"), "raised_by": t.get("created_by_name"),
                     "created_at": (_utc(t.get("created_at")) or now).isoformat(), "status": t.get("status"), "manager": m, "director": d, "total_hours": total, "waiting_at": waiting})
        s = stores.setdefault(store, {"store": store, "tickets": 0, "manager": [], "director": [], "waiting_now": 0, "oldest_waiting_hours": 0.0})
        s["tickets"] += 1
        for k in ("manager", "director"):
            if w.get(k):
                s[k].append(w[k]["hours"])
        if waiting:
            s["waiting_now"] += 1
            s["oldest_waiting_hours"] = max(s["oldest_waiting_hours"], w[waiting]["hours"])
    summary = sorted(({"store": s["store"], "tickets": s["tickets"], "avg_manager_hours": _avg(s["manager"]), "avg_director_hours": _avg(s["director"]),
                       "slowest_hours": max(s["manager"] + s["director"], default=0), "waiting_now": s["waiting_now"], "oldest_waiting_hours": s["oldest_waiting_hours"]}
                      for s in stores.values()), key=lambda x: -((x["avg_manager_hours"] or 0) + (x["avg_director_hours"] or 0)))
    rows.sort(key=lambda r: -r["total_hours"])
    allm = [r["manager"]["hours"] for r in rows if r["manager"]]
    alld = [r["director"]["hours"] for r in rows if r["director"]]
    return {"days": days, "scope": sc, "totals": {"tickets": len(rows), "avg_manager_hours": _avg(allm), "avg_director_hours": _avg(alld),
                                                  "waiting_now": sum(1 for r in rows if r["waiting_at"])},
            "stores": summary, "tickets": rows[:100]}
