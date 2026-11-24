"""pt.585 — SuperAdmin / 007 delete a test or mistaken ticket. The ticket, its comments, activity, escalation log and bell
notifications are moved to `tickets_deleted` (restorable); the number is freed so the next new ticket reuses it (owner:
"the ticket numbers stay in series"). POST (not DELETE) so it also works under the preview Safety Mode."""
import logging
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Tickets"])
NUM_RE = re.compile(r"^(TKT-\d{4})-(\d+)$")
PARTS = (("comments", "ticket_comments", "ticket_id"), ("activity", "ticket_activity", "ticket_id"),
         ("escalation_log", "ticket_escalation_log", "ticket_id"), ("notifications", "notifications", "reference_id"))
SCOPE = {"notifications": {"reference_type": "ticket"}}   # only the ticket's own bell entries


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def can_delete(actor: dict) -> bool:
    from helpers.permissions import is_full_access   # SuperAdmin role or 007
    return bool(actor) and is_full_access(str(actor.get("employee_id") or ""), str(actor.get("role") or ""))


def _actor(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not can_delete(actor):
        raise HTTPException(status_code=403, detail="Only the SuperAdmin (or 007) can delete or restore tickets")
    return actor


async def free_number(number: str, by: str = "") -> None:
    m = NUM_RE.match(number or "")
    if m:
        await db.ticket_number_pool.update_one({"number": number}, {"$setOnInsert": {"number": number, "key": m.group(1), "seq": int(m.group(2)),
                                                                                     "freed_at": _now(), "freed_by": by}}, upsert=True)


async def take_free_number(key: str) -> Optional[str]:
    """The lowest freed number of this year that no live ticket uses (called by generate_ticket_number)."""
    for _ in range(20):
        doc = await db.ticket_number_pool.find_one_and_delete({"key": key}, sort=[("seq", 1)])
        if not doc:
            return None
        if not await db.tickets.find_one({"ticket_id": doc["number"]}, {"_id": 1}):
            return doc["number"]
    return None


async def delete_ticket(ticket_id: str, by: dict, reason: str) -> dict:
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    pr_ids = [x.get("pr_id") for x in (t.get("linked_pr"), t.get("setup_for_pr")) if isinstance(x, dict) and x.get("pr_id")]
    live = await db.proc_requisitions.find_one({"pr_id": {"$in": pr_ids}, "status": {"$nin": ["cancelled", "rejected"]}}, {"_id": 0, "number": 1}) if pr_ids else None
    if live:   # a live purchase request still mirrors its status onto this ticket
        raise HTTPException(status_code=400, detail=f"{ticket_id} is linked to purchase request {live['number']} — cancel or reject that request first, then delete the ticket")
    backup = {"ticket_id": ticket_id, "title": t.get("title") or "", "ticket": t, "reason": reason, "deleted_at": _now(),
              "deleted_by": {"employee_id": str(by.get("employee_id") or ""), "name": by.get("name") or ""}}
    for key, coll, field in PARTS:
        backup[key] = await db[coll].find({field: ticket_id, **SCOPE.get(key, {})}, {"_id": 0}).to_list(5000)
    await db.tickets_deleted.insert_one(dict(backup))   # backup first — only then are the live rows removed (narrow: this ticket only)
    for key, coll, field in PARTS:
        await db[coll].delete_many({field: ticket_id, **SCOPE.get(key, {})})
    await db.tickets.delete_one({"ticket_id": ticket_id})
    # loose ends: a procurement request's setup-ticket link, a spare set aside for it
    await db.proc_requisitions.update_many({"setup_tickets.ticket_id": ticket_id}, {"$pull": {"setup_tickets": {"ticket_id": ticket_id}}})
    await db.it_assets.update_many({"reservation.ticket_id": ticket_id}, {"$unset": {"reservation": ""}})
    await free_number(ticket_id, backup["deleted_by"]["employee_id"])
    logger.info("[tickets] %s deleted by %s (%s)", ticket_id, backup["deleted_by"]["employee_id"], reason)
    return {"ticket_id": ticket_id, "counts": {k: len(backup[k]) for k, _, _ in PARTS}}


class DeleteIn(BaseModel):
    confirm: str
    reason: Optional[str] = ""


@router.post("/tickets/{ticket_id}/delete")
async def delete_ticket_route(ticket_id: str, body: DeleteIn, request: Request):
    actor = _actor(request)
    if (body.confirm or "").strip().upper() != ticket_id.upper():
        raise HTTPException(status_code=400, detail=f"Type the ticket number {ticket_id} to confirm")
    reason = (body.reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(status_code=400, detail="Say why it is deleted (e.g. test ticket)")
    r = await delete_ticket(ticket_id, actor, reason[:300])
    return {"success": True, "message": f"{ticket_id} deleted — a backup is kept and the number goes to the next new ticket", **r}


@router.get("/tickets-deleted")
async def list_deleted(request: Request):
    _actor(request)
    rows = await db.tickets_deleted.find({}, {"_id": 0, "ticket_id": 1, "title": 1, "reason": 1, "deleted_at": 1, "deleted_by": 1,
                                             "ticket.status": 1, "ticket.created_by_name": 1, "ticket.created_at": 1}).sort("deleted_at", -1).to_list(200)
    for r in rows:
        r["number_reused"] = bool(await db.tickets.find_one({"ticket_id": r["ticket_id"]}, {"_id": 1}))
    return {"deleted": rows}


@router.post("/tickets-deleted/{ticket_id}/restore")
async def restore_ticket(ticket_id: str, request: Request):
    actor = _actor(request)
    b = await db.tickets_deleted.find_one({"ticket_id": ticket_id}, {"_id": 0}, sort=[("deleted_at", -1)])
    if not b:
        raise HTTPException(status_code=404, detail="No deleted ticket with that number")
    new_id = ticket_id
    if await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 1}):   # the number went to a newer ticket → restore under a fresh one
        from routes.tickets import generate_ticket_number
        new_id = await generate_ticket_number()
    else:
        await db.ticket_number_pool.delete_one({"number": ticket_id})
    t = {**b["ticket"], "ticket_id": new_id}
    if "ticket_number" in t:
        t["ticket_number"] = new_id
    await db.tickets.insert_one(t)
    for key, coll, field in PARTS:
        rows = [{**r, field: new_id} for r in b.get(key) or []]
        if rows:
            await db[coll].insert_many(rows)
    await db.ticket_activity.insert_one({"ticket_id": new_id, "action": "restored", "performed_by": str(actor.get("employee_id") or ""),
                                         "performed_by_name": actor.get("name") or "", "created_at": datetime.now(timezone.utc),
                                         "details": f"Restored from the deleted-tickets backup{f' (was {ticket_id})' if new_id != ticket_id else ''}"})
    await db.tickets_deleted.delete_one({"ticket_id": ticket_id, "deleted_at": b["deleted_at"]})
    return {"success": True, "ticket_id": new_id, "message": f"Restored as {new_id}" + (f" — {ticket_id} is now used by a newer ticket" if new_id != ticket_id else "")}


async def remove_test_ticket_585() -> Optional[str]:
    """Owner 24/11: TKT-2026-00018 was a test (setup ticket of the deleted test request PR-2026-0088) — removed once on live."""
    from pymongo.errors import DuplicateKeyError
    t = await db.tickets.find_one({"ticket_id": "TKT-2026-00018", "setup_for_pr.number": "PR-2026-0088"}, {"_id": 0, "ticket_id": 1})
    if not t or await db.proc_requisitions.find_one({"number": "PR-2026-0088"}, {"_id": 1}):
        return None
    try:
        await db.boot_fixes.insert_one({"_id": "pt585_delete_TKT-2026-00018", "at": _now()})
    except DuplicateKeyError:
        return None
    await delete_ticket("TKT-2026-00018", {"employee_id": "system", "name": "Nishka One (owner request 24/11)"}, "Test ticket — setup ticket of the deleted test request PR-2026-0088")
    return "TKT-2026-00018"
