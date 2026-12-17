"""Service Desk, phase 1 — features taken from the Nishka Service Desk (MERN) app and added to the existing ticket module.

* Support groups: a group (for example "Infra Team") covers one or more ticket categories and has members. With round-robin on,
  a new ticket of those categories goes to the next member who is available, instead of the category's Level 1.
  The issue type's own person ('Goes to') still comes first; Level 1 stays the fallback when nobody in the group is available.
* Availability: a member is skipped while marked "away" or on approved leave (HR leave requests) today.
* Incident or request: every issue type line has a kind. Incidents skip the manager / HOD approval; requests keep it.
  Payment-mode corrections, KYC and the store IT / Finance chains keep their own approval steps either way.
  Lines without a kind count as requests, so nothing changes until an admin marks a line as an incident.
* SLA by priority: the time to the first response is set per priority (settings `sla_settings`); an hourly job tells the
  handler once when it has passed with no response. The time to fix stays on each issue type line, as before.
* Canned replies: saved reply texts with {name} {id} {title} {tech}; shared ones (admins) and each person's own.
"""
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/service-desk", tags=["service-desk"])

KINDS = ("incident", "request")
PRIORITIES = ("critical", "high", "medium", "low")
UAE = timedelta(hours=4)
ADMIN_PAGES = ("ticket-categories-mgmt", "ticket-routing")
SLA_PAGES = ("helpdesk-settings", "settings")
MAX_MEMBERS = 50
OPEN = ["open", "approved", "assigned", "in_progress", "waiting_user", "escalated"]


# ---------------------------------------------------------------- helpers used by the ticket module

def kind_of(line: Optional[dict]) -> str:
    k = str((line or {}).get("kind") or "").strip().lower()
    return k if k in KINDS else "request"


def _today_uae() -> str:
    return (datetime.now(timezone.utc) + UAE).strftime("%Y-%m-%d")


async def _on_leave(eids: List[str], day: Optional[str] = None) -> set:
    day = day or _today_uae()
    if not eids:
        return set()
    rows = db.leave_requests.find({"employee_id": {"$in": eids}, "status": "approved", "start_date": {"$lte": day}, "end_date": {"$gte": day}},
                                  {"_id": 0, "employee_id": 1})
    return {r["employee_id"] async for r in rows}


async def _away() -> dict:
    return {r["employee_id"]: r async for r in db.ticket_desk_availability.find({"available": False}, {"_id": 0})}


async def member_states(members: List[dict]) -> List[dict]:
    """Each member with `state`: available · away · on_leave · inactive."""
    eids = [m["employee_id"] for m in members]
    active = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": eids}, "is_active": {"$ne": False}, "status": {"$ne": "inactive"}},
                                                                {"_id": 0, "employee_id": 1, "name": 1})}
    leave, away = await _on_leave(eids), await _away()
    out = []
    for m in members:
        e = m["employee_id"]
        state = "inactive" if e not in active else "on_leave" if e in leave else "away" if e in away else "available"
        out.append({**m, "name": (active.get(e) or {}).get("name") or m.get("name") or e, "state": state, "away_note": (away.get(e) or {}).get("note") or ""})
    return out


async def group_for(category: Optional[str]) -> Optional[dict]:
    if not category:
        return None
    return await db.ticket_support_groups.find_one({"is_active": True, "categories": category}, {"_id": 0})


async def pick_from_group(category: Optional[str], dry_run: bool = False) -> Optional[dict]:
    """Next available member of the category's support group (round-robin) → {employee_id, name, group}; None when there is no such group or nobody is available."""
    g = await group_for(category)
    if not g or not g.get("round_robin") or not g.get("members"):
        return None
    ready = [m for m in await member_states(g["members"]) if m["state"] == "available"]
    if not ready:
        return None
    if dry_run:
        n = int(g.get("rr_next") or 0)
    else:
        before = await db.ticket_support_groups.find_one_and_update({"group_id": g["group_id"]}, {"$inc": {"rr_next": 1}}, projection={"_id": 0, "rr_next": 1})
        n = int((before or {}).get("rr_next") or 0)
    m = ready[n % len(ready)]
    return {"employee_id": m["employee_id"], "name": m["name"], "group": {"group_id": g["group_id"], "name": g["name"]}}


async def sla_priorities() -> dict:
    from routes.tickets import TICKET_PRIORITIES
    s = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0, "config": 1}) or {}
    saved = ((s.get("config") or {}).get("priorities") or {})
    out = {}
    for p in PRIORITIES:
        base = TICKET_PRIORITIES.get(p) or {}
        row = saved.get(p) or {}
        out[p] = {"label": base.get("label") or p.title(), "color": base.get("color"),
                  "response_hours": float(row.get("response_hours") or base.get("response_hours") or 4),
                  "resolution_hours": float(row.get("resolution_hours") or base.get("resolution_hours") or 24)}
    return out


async def response_hours(priority: str) -> float:
    return (await sla_priorities()).get(priority, {}).get("response_hours") or 4.0


async def mark_response(ticket: dict, by: str, at: datetime) -> None:
    """The handler wrote on the ticket: that is its first response."""
    if ticket.get("first_response_at") or str(by) != str(ticket.get("assigned_to") or ""):
        return
    await db.tickets.update_one({"ticket_id": ticket["ticket_id"], "first_response_at": None}, {"$set": {"first_response_at": at}})


async def run_response_sla(force: bool = False, dry_run: bool = False) -> dict:
    """Hourly, in the escalation window: an assigned ticket with no first response after its priority's response time → the handler is told once (app bell)."""
    from routes.ticket_escalation import _ping, engine_settings, ticket_link
    now = datetime.now(timezone.utc)
    s = await engine_settings()
    if not force and not (int(s["esc_start"]) <= (now + UAE).hour < int(s["esc_end"])):
        return {"skipped": True, "reason": "outside the escalation hours", "sent": 0}
    q = {"status": {"$in": OPEN}, "assigned_to": {"$nin": [None, ""]}, "first_response_at": None, "started_at": {"$in": [None]},
         "sla_response_due": {"$lt": now}, "sla_response_alert": {"$exists": False}, "is_test": {"$ne": True}}
    sent, rows = 0, []
    async for t in db.tickets.find(q, {"_id": 0, "ticket_id": 1, "title": 1, "assigned_to": 1, "assigned_to_name": 1, "priority": 1, "sla_response_due": 1, "created_by_name": 1}):
        due = t["sla_response_due"]
        due = due if due.tzinfo else due.replace(tzinfo=timezone.utc)
        over = round((now - due).total_seconds() / 3600, 1)
        rows.append({"ticket_id": t["ticket_id"], "to": t.get("assigned_to_name"), "hours_over": over})
        if dry_run:
            continue
        claimed = await db.tickets.update_one({"ticket_id": t["ticket_id"], "sla_response_alert": {"$exists": False}},
                                              {"$set": {"sla_response_alert": {"at": now, "hours_over": over, "to": t["assigned_to"]}}})
        if not claimed.modified_count:
            continue
        msg = f"No reply yet on {t['ticket_id']} ({t.get('priority')}) from {t.get('created_by_name') or 'the requester'}: {t.get('title')}. The first reply was due {over:g} h ago."
        await _ping(t["assigned_to"], f"⏱ First reply overdue · {t['ticket_id']}", msg, f"{msg} Open: {ticket_link(t['ticket_id'])}", "ticket_sla_response", t["ticket_id"], whatsapp=False)
        sent += 1
    return {"sent": sent, "tickets": rows}


# ---------------------------------------------------------------- access

async def _signed_in(request: Request) -> dict:
    from helpers.session_auth import current_actor
    a = current_actor(request)
    if not a:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return a


async def _is_admin(request: Request, pages=ADMIN_PAGES) -> bool:
    from helpers.session_auth import require_admin
    try:
        await require_admin(request, *pages)
        return True
    except HTTPException:
        return False


async def _admin(request: Request, pages=ADMIN_PAGES) -> dict:
    from helpers.session_auth import require_admin
    return await require_admin(request, *pages)


def _clean(s: Optional[str], lo: int, hi: int, what: str) -> str:
    v = re.sub(r"\s+", " ", str(s or "")).strip()
    if not lo <= len(v) <= hi:
        raise HTTPException(status_code=400, detail=f"{what}: {lo}–{hi} characters")
    return v


async def _people(eids: List[str]) -> List[dict]:
    seen, out = set(), []
    for e in eids:
        e = str(e or "").strip()
        if e and e not in seen:
            seen.add(e)
            out.append(e)
    if len(out) > MAX_MEMBERS:
        raise HTTPException(status_code=400, detail=f"A group can have at most {MAX_MEMBERS} members")
    found = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": out}, "is_active": {"$ne": False}, "status": {"$ne": "inactive"}}, {"_id": 0, "employee_id": 1, "name": 1})}
    missing = [e for e in out if e not in found]
    if missing:
        raise HTTPException(status_code=400, detail=f"Not on the active staff list: {', '.join(missing)}")
    return [{"employee_id": e, "name": found[e].get("name") or e} for e in out]


async def _categories(ids: List[str], group_id: Optional[str]) -> List[str]:
    ids = list(dict.fromkeys(str(c).strip() for c in ids if str(c or "").strip()))
    known = {c["category_id"] async for c in db.ticket_categories.find({"category_id": {"$in": ids}}, {"_id": 0, "category_id": 1})}
    bad = [c for c in ids if c not in known]
    if bad:
        raise HTTPException(status_code=400, detail=f"Unknown category: {', '.join(bad)}")
    taken = db.ticket_support_groups.find({"is_active": True, "categories": {"$in": ids}, "group_id": {"$ne": group_id}}, {"_id": 0, "name": 1, "categories": 1})
    async for g in taken:
        both = sorted(set(g["categories"]) & set(ids))
        raise HTTPException(status_code=400, detail=f"{', '.join(both)} already belongs to the group '{g['name']}' — a category can be in one group only")
    return ids


# ---------------------------------------------------------------- setup screen

@router.get("/setup")
async def setup(request: Request):
    await _signed_in(request)
    groups = []
    async for g in db.ticket_support_groups.find({"is_active": True}, {"_id": 0}).sort("name", 1):
        g["members"] = await member_states(g.get("members") or [])
        nxt = await pick_from_group((g.get("categories") or [None])[0], dry_run=True) if g.get("categories") else None
        g["next_member"] = (nxt or {}).get("name")
        groups.append(g)
    cats = []
    async for c in db.ticket_categories.find({"is_active": {"$ne": False}}, {"_id": 0, "category_id": 1, "name": 1, "types": 1}).sort("name", 1):
        cats.append({"category_id": c["category_id"], "name": c.get("name") or c["category_id"],
                     "types": [{"code": t.get("code"), "name": t.get("name"), "priority": t.get("priority"), "sla_hours": t.get("sla_hours"), "kind": kind_of(t)} for t in c.get("types") or []]})
    return {"groups": groups, "categories": cats, "sla": await sla_priorities(),
            "can_admin": await _is_admin(request), "can_edit_sla": await _is_admin(request, SLA_PAGES)}


# ---------------------------------------------------------------- support groups

class GroupIn(BaseModel):
    name: str
    description: str = ""
    categories: List[str] = []
    member_ids: List[str] = []
    round_robin: bool = True


@router.post("/groups")
async def create_group(body: GroupIn, request: Request):
    actor = await _admin(request)
    name = _clean(body.name, 2, 60, "Group name")
    if await db.ticket_support_groups.find_one({"is_active": True, "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}):
        raise HTTPException(status_code=400, detail=f"A group called '{name}' already exists")
    gid = f"SG-{uuid.uuid4().hex[:8].upper()}"
    now = datetime.now(timezone.utc)
    doc = {"group_id": gid, "name": name, "description": str(body.description or "").strip()[:300], "categories": await _categories(body.categories, gid),
           "members": await _people(body.member_ids), "round_robin": bool(body.round_robin), "rr_next": 0, "is_active": True,
           "created_by": actor.get("employee_id"), "created_at": now, "updated_at": now}
    await db.ticket_support_groups.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/groups/{group_id}")
async def update_group(group_id: str, body: GroupIn, request: Request):
    actor = await _admin(request)
    g = await db.ticket_support_groups.find_one({"group_id": group_id, "is_active": True}, {"_id": 0})
    if not g:
        raise HTTPException(status_code=404, detail="Group not found")
    name = _clean(body.name, 2, 60, "Group name")
    if await db.ticket_support_groups.find_one({"is_active": True, "group_id": {"$ne": group_id}, "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}):
        raise HTTPException(status_code=400, detail=f"A group called '{name}' already exists")
    upd = {"name": name, "description": str(body.description or "").strip()[:300], "categories": await _categories(body.categories, group_id),
           "members": await _people(body.member_ids), "round_robin": bool(body.round_robin), "updated_by": actor.get("employee_id"), "updated_at": datetime.now(timezone.utc)}
    await db.ticket_support_groups.update_one({"group_id": group_id}, {"$set": upd})
    return {**g, **upd}


@router.delete("/groups/{group_id}")
async def delete_group(group_id: str, request: Request):
    actor = await _admin(request)
    r = await db.ticket_support_groups.update_one({"group_id": group_id, "is_active": True},
                                                  {"$set": {"is_active": False, "removed_by": actor.get("employee_id"), "removed_at": datetime.now(timezone.utc)}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Group not found")
    return {"success": True}


@router.get("/people")
async def people(request: Request, q: str = ""):
    """Staff search for group members — name and employee ID only, for the people who set up groups."""
    await _admin(request)
    if len(q.strip()) < 2:
        return {"people": []}
    rx = {"$regex": re.escape(q.strip()[:40]), "$options": "i"}
    flt = {"is_active": {"$ne": False}, "status": {"$ne": "inactive"}, "$or": [{"name": rx}, {"employee_id": rx}]}
    return {"people": [u async for u in db.users.find(flt, {"_id": 0, "employee_id": 1, "name": 1}).sort("name", 1).limit(12)]}


# ---------------------------------------------------------------- availability

class AvailabilityIn(BaseModel):
    available: bool
    note: str = Field("", max_length=120)


@router.put("/availability/{employee_id}")
async def set_availability(employee_id: str, body: AvailabilityIn, request: Request):
    actor = await _signed_in(request)
    if str(actor.get("employee_id")) != str(employee_id) and not await _is_admin(request):
        raise HTTPException(status_code=403, detail="You can change only your own availability")
    if not await db.ticket_support_groups.find_one({"is_active": True, "members.employee_id": employee_id}, {"_id": 1}):
        raise HTTPException(status_code=400, detail="This person is not in a support group")
    await db.ticket_desk_availability.update_one({"employee_id": employee_id}, {"$set": {
        "employee_id": employee_id, "available": bool(body.available), "note": "" if body.available else str(body.note or "").strip(),
        "updated_by": actor.get("employee_id"), "updated_at": datetime.now(timezone.utc)}}, upsert=True)
    return {"success": True, "available": bool(body.available)}


@router.get("/my-availability")
async def my_availability(request: Request):
    actor = await _signed_in(request)
    eid = str(actor.get("employee_id"))
    groups = [g["name"] async for g in db.ticket_support_groups.find({"is_active": True, "members.employee_id": eid}, {"_id": 0, "name": 1})]
    admin = await _is_admin(request)
    if not groups:
        return {"member": False, "can_admin": admin}
    st = (await member_states([{"employee_id": eid, "name": actor.get("name")}]))[0]
    return {"member": True, "can_admin": admin, "groups": groups, "state": st["state"], "note": st["away_note"]}


# ---------------------------------------------------------------- incident or request

class KindIn(BaseModel):
    category_id: str
    code: str
    kind: str


@router.put("/type-kind")
async def set_type_kind(body: KindIn, request: Request):
    actor = await _admin(request)
    kind = str(body.kind or "").strip().lower()
    if kind not in KINDS:
        raise HTTPException(status_code=400, detail="Kind must be 'incident' or 'request'")
    r = await db.ticket_categories.update_one({"category_id": body.category_id, "types.code": body.code},
                                              {"$set": {"types.$.kind": kind, "updated_at": datetime.now(timezone.utc).isoformat()}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Issue type not found")
    logger.info("[service-desk] %s set %s/%s to %s", actor.get("employee_id"), body.category_id, body.code, kind)
    return {"success": True, "kind": kind}


# ---------------------------------------------------------------- SLA by priority (first response)

class SlaIn(BaseModel):
    response_hours: dict


@router.put("/sla")
async def set_sla(body: SlaIn, request: Request):
    await _admin(request, SLA_PAGES)
    from routes.settings import DEFAULT_SLA_SETTINGS
    s = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0, "config": 1}) or {}
    cfg = s.get("config") or {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_SLA_SETTINGS.items()}
    pr = {p: dict(v) for p, v in (cfg.get("priorities") or DEFAULT_SLA_SETTINGS["priorities"]).items()}
    for p, h in (body.response_hours or {}).items():
        if p not in PRIORITIES:
            raise HTTPException(status_code=400, detail=f"Unknown priority: {p}")
        try:
            h = float(h)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail=f"{p}: enter hours as a number")
        if not 0.25 <= h <= 168:
            raise HTTPException(status_code=400, detail=f"{p}: between 0.25 and 168 hours")
        pr.setdefault(p, {})["response_hours"] = h
    cfg["priorities"] = pr
    await db.settings.update_one({"setting_type": "sla_settings"}, {"$set": {"setting_type": "sla_settings", "config": cfg, "updated_at": datetime.utcnow()}}, upsert=True)
    return {"success": True, "sla": await sla_priorities()}


# ---------------------------------------------------------------- canned replies

class CannedIn(BaseModel):
    title: str
    body: str
    shared: bool = False


def _canned_out(r: dict, me: str, admin: bool) -> dict:
    mine = r.get("owner_id") == me
    return {**r, "shared": not r.get("owner_id"), "can_edit": mine or (admin and not r.get("owner_id"))}


@router.get("/canned")
async def list_canned(request: Request):
    actor = await _signed_in(request)
    me, admin = str(actor.get("employee_id")), await _is_admin(request)
    rows = db.ticket_canned_replies.find({"is_active": True, "$or": [{"owner_id": None}, {"owner_id": me}]}, {"_id": 0}).sort("title", 1)
    return {"replies": [_canned_out(r, me, admin) async for r in rows], "can_share": admin}


@router.post("/canned")
async def create_canned(body: CannedIn, request: Request):
    actor = await _signed_in(request)
    me = str(actor.get("employee_id"))
    if body.shared and not await _is_admin(request):
        raise HTTPException(status_code=403, detail="Only an administrator can save a reply for everyone")
    now = datetime.now(timezone.utc)
    doc = {"reply_id": f"CR-{uuid.uuid4().hex[:8].upper()}", "title": _clean(body.title, 2, 60, "Title"), "body": str(body.body or "").strip(),
           "owner_id": None if body.shared else me, "created_by": me, "created_by_name": actor.get("name") or me, "is_active": True, "created_at": now, "updated_at": now}
    if not 2 <= len(doc["body"]) <= 2000:
        raise HTTPException(status_code=400, detail="Reply text: 2–2000 characters")
    await db.ticket_canned_replies.insert_one(doc)
    doc.pop("_id", None)
    return _canned_out(doc, me, True)


async def _editable(reply_id: str, request: Request) -> dict:
    actor = await _signed_in(request)
    r = await db.ticket_canned_replies.find_one({"reply_id": reply_id, "is_active": True}, {"_id": 0})
    if not r:
        raise HTTPException(status_code=404, detail="Reply not found")
    if r.get("owner_id") != str(actor.get("employee_id")) and not (not r.get("owner_id") and await _is_admin(request)):
        raise HTTPException(status_code=403, detail="You can change only your own replies")
    return r


@router.put("/canned/{reply_id}")
async def update_canned(reply_id: str, body: CannedIn, request: Request):
    r = await _editable(reply_id, request)
    text = str(body.body or "").strip()
    if not 2 <= len(text) <= 2000:
        raise HTTPException(status_code=400, detail="Reply text: 2–2000 characters")
    upd = {"title": _clean(body.title, 2, 60, "Title"), "body": text, "updated_at": datetime.now(timezone.utc)}
    await db.ticket_canned_replies.update_one({"reply_id": reply_id}, {"$set": upd})
    return {**r, **upd}


@router.delete("/canned/{reply_id}")
async def delete_canned(reply_id: str, request: Request):
    await _editable(reply_id, request)
    await db.ticket_canned_replies.update_one({"reply_id": reply_id}, {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc)}})
    return {"success": True}


class FillIn(BaseModel):
    ticket_id: str


@router.post("/canned/{reply_id}/fill")
async def fill_canned(reply_id: str, body: FillIn, request: Request):
    """The reply text with {name} (requester's first name), {id}, {title} and {tech} (you) filled in."""
    actor = await _signed_in(request)
    me = str(actor.get("employee_id"))
    r = await db.ticket_canned_replies.find_one({"reply_id": reply_id, "is_active": True, "$or": [{"owner_id": None}, {"owner_id": me}]}, {"_id": 0})
    if not r:
        raise HTTPException(status_code=404, detail="Reply not found")
    t = await db.tickets.find_one({"ticket_id": body.ticket_id}, {"_id": 0, "ticket_id": 1, "title": 1, "created_by_name": 1})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    first = (str(t.get("created_by_name") or "").split() or [""])[0]
    vals = {"name": first.title() if first.isupper() else first, "id": t["ticket_id"], "title": t.get("title") or "", "tech": actor.get("name") or me}
    text = r["body"]
    for k, v in vals.items():
        text = text.replace("{" + k + "}", v)
    return {"text": text}
