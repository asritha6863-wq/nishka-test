"""pt.330 — Ticket satisfaction: one-tap 1–5 rating when the store confirms the fix (WhatsApp star links + app), late rating on closed
tickets within `rating_days`, low ratings (≤ low_rating_max) copied to the category's Level 2 + the resolver. Averages feed the scorecard."""
import logging
import uuid
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes.ticket_escalation import LOG, _ddmm, _dt, _now, _ping, _summary, board_access, engine_settings, ticket_link

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tickets", tags=["Tickets"])
RATEABLE = ("pending_confirmation", "resolved", "closed")
STARS = {1: "★☆☆☆☆ Poor", 2: "★★☆☆☆ Below par", 3: "★★★☆☆ OK", 4: "★★★★☆ Good", 5: "★★★★★ Excellent"}


class RateIn(BaseModel):
    rating: int
    comment: Optional[str] = ""


def _valid(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= int(v) <= 5


def rating_links(ticket_id: str) -> str:
    base = ticket_link(ticket_id)
    return "\n".join(f"{STARS[n]} → {base}?rate={n}" for n in range(1, 6))


def rating_window(ticket: dict, s: dict) -> dict:
    anchor = _dt(ticket.get("closed_at")) or _dt(ticket.get("resolved_at"))
    days = int(s.get("rating_days") or 14)
    until = anchor + timedelta(days=days) if anchor else None
    return {"days": days, "until": until.isoformat() if until else None, "until_ddmm": _ddmm(until) if until else "", "open": bool(until and _now() < until)}


async def can_rate(ticket: dict, eid: str) -> bool:
    """The requester, or the store's manager / director (Branch Management)."""
    if not eid:
        return False
    if eid == str(ticket.get("created_by") or ""):
        return True
    b = await db.branches.find_one({"branch_id": str(ticket.get("store_id") or "").upper()}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
    if eid in (str(b.get("manager_id") or ""), str(b.get("director_id") or "")):
        return True
    from routes.ticket_item_handover import extra_confirmer   # pt.650 — the named receiver of a hand-over · Head Office: the requester's manager
    return eid not in (str(ticket.get("assigned_to") or ""), str(ticket.get("resolved_by") or "")) and await extra_confirmer(ticket, eid)


async def can_follow_up(ticket: dict, actor: dict) -> bool:
    """Who may log 'Called the store' on a low rating: admins, IT head, the category's Level 2, the owner / resolver."""
    from helpers.session_auth import actor_rank
    from routes.ticket_setup import is_it_head
    eid = str((actor or {}).get("employee_id") or "")
    if not eid:
        return False
    if actor_rank(actor) >= 1000 or eid in (str(ticket.get("assigned_to") or ""), str(ticket.get("resolved_by") or "")) or await is_it_head(eid):
        return True
    routing = await db.ticket_routing_settings.find_one({"category": ticket.get("category")}, {"_id": 0, "level_2": 1}) or {}
    return eid == str((routing.get("level_2") or {}).get("employee_id") or "")


async def rating_state(ticket: dict, actor) -> dict:
    """Attached to GET /tickets/{id}: current stars + what the viewer may do (confirm_and_rate · rate · change · nothing)."""
    actor = actor if isinstance(actor, dict) else {"employee_id": str(actor or "")}
    eid = str(actor.get("employee_id") or "")
    s = await engine_settings()
    win = rating_window(ticket, s)
    value = ticket.get("store_rating")
    rated = _valid(value)
    prompt = None
    if ticket.get("status") in RATEABLE and await can_rate(ticket, eid):
        if ticket.get("status") in ("pending_confirmation", "resolved"):
            from routes.ticket_store_confirm import escalated, may_confirm_escalated   # pt.596 — after the escalation only Javeed / picked people / admins confirm
            prompt = None if ticket.get("setup_for_pr") or (escalated(ticket) and not await may_confirm_escalated(eid)) else "confirm_and_rate"
        elif win["open"]:
            prompt = "change" if rated else "rate"
    return {"value": int(value) if rated else None, "comment": ticket.get("store_feedback") or "", "at": _dt(ticket.get("rated_at")).isoformat() if _dt(ticket.get("rated_at")) else None,
            "at_ddmm": _ddmm(ticket.get("rated_at")), "by_name": ticket.get("rated_by_name") or "", "can_rate": bool(prompt), "prompt": prompt, "window": win,
            "low": bool(rated and int(value) <= int(s.get("low_rating_max") or 2)), "low_alert": ticket.get("low_rating_alert"), "labels": STARS,
            "can_follow_up": bool(ticket.get("low_rating_alert")) and not (ticket.get("low_rating_alert") or {}).get("follow_up") and await can_follow_up(ticket, actor)}


async def after_rated(ticket: dict, rating: int, comment: str, by: str, by_name: str, tell_resolver: bool) -> dict:
    """Shared by confirm-with-stars and /rate: stamps rated_at/by, copies Level 2 (+ resolver) on a low rating, else tells the resolver."""
    tid = ticket["ticket_id"]
    now = _now()
    s = await engine_settings()
    low = rating <= int(s.get("low_rating_max") or 2)
    upd = {"store_rating": int(rating), "rated_at": now, "rated_by": by, "rated_by_name": by_name, "updated_at": now}
    if comment:
        upd["store_feedback"] = comment
    await db.tickets.update_one({"ticket_id": tid}, {"$set": upd})
    out = {"rating": int(rating), "low": low, "notified": []}
    resolver = str(ticket.get("resolved_by") or ticket.get("assigned_to") or "")
    quote = f": “{comment[:160]}”" if comment else ""
    if low:
        routing = await db.ticket_routing_settings.find_one({"category": ticket.get("category")}, {"_id": 0}) or {}
        l2 = str((routing.get("level_2") or {}).get("employee_id") or "")
        lead = f"{by_name} rated the fix on {tid} {rating}/5{quote}. Owner: {ticket.get('assigned_to_name') or '—'} · {ticket.get('title') or ''}"
        wa = f"⭐ Low rating {rating}/5 · {_summary(ticket)} | {lead} | Open: {ticket_link(tid)} | Called the store? Tap to log it: {ticket_link(tid)}?followup=called"
        for eid in dict.fromkeys([l2, resolver]):
            if eid and eid != by:
                out["notified"].append(await _ping(eid, f"⭐ Low rating {rating}/5 · {tid}", lead, wa, "ticket_low_rating", tid, whatsapp=(eid == l2)))
        await db.tickets.update_one({"ticket_id": tid}, {"$set": {"low_rating_alert": {"at": now.isoformat(), "rating": int(rating), "to": [r["name"] or r["employee_id"] for r in out["notified"]]}}})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "low_rating_alert", "performed_by": by, "performed_by_name": by_name,
                                             "details": f"Low rating {rating}/5 — {', '.join(r['name'] or r['employee_id'] for r in out['notified']) or 'nobody'} told", "created_at": now})
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "low_rating", "ticket_id": tid, "store": ticket.get("store_name") or ticket.get("store_id"), "rating": int(rating), "at": now.isoformat(), "by": by, "notified": out["notified"]})
    elif tell_resolver and resolver and resolver != by:
        out["notified"].append(await _ping(resolver, f"⭐ Rated {rating}/5 · {tid}", f"{by_name} rated your fix {rating}/5{quote}", "", "ticket_rated", tid, whatsapp=False))
    return out


async def prompt_rating(ticket: dict) -> Optional[dict]:
    """Store confirmed without stars → in-app nudge to the requester (one tap on the ticket page)."""
    eid = str(ticket.get("created_by") or "")
    if not eid:
        return None
    win = rating_window(ticket, await engine_settings())
    return await _ping(eid, f"⭐ Rate the fix · {ticket['ticket_id']}", f"How was the fix on {ticket.get('title') or ticket['ticket_id']}? Tap a star on the ticket — open until {win['until_ddmm'] or 'the window closes'}.", "", "ticket_rate_prompt", ticket["ticket_id"], whatsapp=False)


async def notify_fix_ready(ticket: dict) -> dict:
    """IT marked it fixed → requester WhatsApp with one-tap confirm & rate links (the in-app note is written by resolve_ticket)."""
    from routes.procurement_alerts import _contacts
    from routes.whatsapp_service import send_whatsapp_text
    tid, eid = ticket["ticket_id"], str(ticket.get("created_by") or "")
    people = await _contacts({"employee_id": eid}) if eid else []
    row = {"employee_id": eid, "name": people[0]["name"] if people else "", "whatsapp": "no mobile"}
    if not people or not people[0].get("mobile"):
        return row
    notes = str(ticket.get("resolution_notes") or "").strip()
    text = (f"✅ Fixed? · {_summary(ticket)} | {ticket.get('assigned_to_name') or 'IT'} marked it as fixed" + (f": {notes[:140]}" if notes else "") +
            f" | Tap ONE star to confirm & rate — that closes the ticket:\n{rating_links(tid)}\nNot fixed? Open the ticket and tap “No, still broken”: {ticket_link(tid)}")
    try:
        r = await send_whatsapp_text(people[0]["mobile"], text, context={"module": "routes.ticket_rating", "kind": "ticket_fix_ready", "ticket_id": tid, "employee_id": eid})
    except Exception as e:  # noqa: BLE001
        r = {"success": False, "error": str(e)}
    row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
    return row


@router.post("/{ticket_id}/rate")
async def rate_ticket(ticket_id: str, body: RateIn, request: Request):
    """One tap: on a ticket waiting for the store it confirms AND rates (closes it); on a closed ticket it sets / changes the stars within the window."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not _valid(body.rating):
        raise HTTPException(status_code=400, detail="Rating must be 1–5 stars")
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    eid, name = str(actor.get("employee_id") or ""), actor.get("name") or str(actor.get("employee_id") or "")
    if not await can_rate(t, eid):
        raise HTTPException(status_code=403, detail="Only the requester or the store's manager / director can rate this fix")
    comment = (body.comment or "").strip()[:500]
    rating = int(body.rating)
    if t.get("status") in ("pending_confirmation", "resolved"):
        if t.get("setup_for_pr"):
            raise HTTPException(status_code=400, detail="Setup tickets are confirmed from the hand-over card")
        from routes.tickets import confirm_ticket
        await confirm_ticket(ticket_id, confirmed_by=eid, feedback=comment, rating=rating)
        fresh = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "low_rating_alert": 1, "store_rating": 1})
        return {"success": True, "closed": True, "rating": rating, "low": bool(fresh.get("low_rating_alert")), "message": f"Thanks — confirmed and rated {rating}/5. Ticket closed."}
    if t.get("status") != "closed":
        raise HTTPException(status_code=400, detail="This ticket is not ready to be rated yet")
    win = rating_window(t, await engine_settings())
    if not win["open"]:
        raise HTTPException(status_code=400, detail=f"The rating window closed on {win['until_ddmm'] or '—'}")
    prev = t.get("store_rating")
    res = await after_rated(t, rating, comment, eid, name, tell_resolver=True)
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "rated", "old_value": str(prev) if _valid(prev) else None, "new_value": str(rating), "performed_by": eid, "performed_by_name": name,
                                         "details": (f"Rating changed {int(prev)}/5 → {rating}/5" if _valid(prev) else f"Rated {rating}/5") + (f" — {comment[:120]}" if comment else ""), "created_at": _now()})
    return {"success": True, "closed": False, "rating": rating, "low": res["low"], "message": (f"Rating updated to {rating}/5." if _valid(prev) else f"Thanks — rated {rating}/5.")}


# ───────────────────────── pt.331 — low-rating follow-up ("Called the store") ─────────────────────────
class FollowUpIn(BaseModel):
    note: Optional[str] = ""


@router.post("/{ticket_id}/low-rating/follow-up")
async def low_rating_follow_up(ticket_id: str, body: FollowUpIn, request: Request):
    """One tap: logs that the store was called about its low rating; requester told in-app; shows on the ticket + scorecard Excel."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    alert = t.get("low_rating_alert")
    if not alert:
        raise HTTPException(status_code=400, detail="This ticket has no low-rating alert")
    if not await can_follow_up(t, actor):
        raise HTTPException(status_code=403, detail="Only IT Level 2, the ticket owner, the IT head or admins can log the follow-up")
    if alert.get("follow_up"):
        return {"success": True, "already": True, "follow_up": alert["follow_up"]}
    eid, name = str(actor.get("employee_id") or ""), actor.get("name") or str(actor.get("employee_id") or "")
    now = _now()
    note = (body.note or "").strip()[:500]
    fu = {"by": eid, "by_name": name, "at": now.isoformat(), "at_ddmm": _ddmm(now), "note": note, "via": "called"}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"low_rating_alert.follow_up": fu, "updated_at": now}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "low_rating_follow_up", "performed_by": eid, "performed_by_name": name,
                                         "details": f"Called the store after the {alert.get('rating')}/5 rating" + (f" — {note}" if note else ""), "created_at": now})
    first = name.split()[0].title() if name else "IT"
    told = []
    req = str(t.get("created_by") or "")
    if req and req != eid:
        told.append(await _ping(req, f"📞 {first} called about your rating · {ticket_id}", f"{first} followed up on your {alert.get('rating')}/5 rating for {t.get('title') or ticket_id}." + (f" Note: {note}" if note else ""), "", "ticket_low_rating_followed", ticket_id, whatsapp=False))
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "low_rating_follow_up", "ticket_id": ticket_id, "store": t.get("store_name") or t.get("store_id"), "rating": alert.get("rating"), "at": now.isoformat(), "by": eid, "note": note, "notified": told})
    return {"success": True, "already": False, "follow_up": fu, "notified": told}


@router.get("/escalation/low-ratings")
async def low_ratings(request: Request, days: int = 30):
    """Board viewers: low ratings in the window with their follow-up state (and whether the viewer may log one)."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor or not await board_access(actor):
        raise HTTPException(status_code=403, detail="The low-ratings list is for IT, directors and management")
    days = min(max(int(days or 30), 1), 120)
    since = (_now() - timedelta(days=days)).isoformat()
    rows = []
    async for t in db.tickets.find({"low_rating_alert.at": {"$gte": since}}, {"_id": 0, "ticket_id": 1, "title": 1, "store_name": 1, "store_id": 1, "status": 1, "store_rating": 1, "store_feedback": 1, "rated_by_name": 1, "assigned_to_name": 1, "assigned_to": 1, "resolved_by": 1, "category": 1, "low_rating_alert": 1}).sort("low_rating_alert.at", -1).limit(50):
        a = t.get("low_rating_alert") or {}
        rows.append({"ticket_id": t["ticket_id"], "title": t.get("title") or "", "store": t.get("store_name") or t.get("store_id") or "", "status": t.get("status"), "rating": a.get("rating") or t.get("store_rating"),
                     "comment": t.get("store_feedback") or "", "rated_by": t.get("rated_by_name") or "", "rated_ddmm": _ddmm(a.get("at")), "owner": t.get("assigned_to_name") or "", "told": a.get("to") or [],
                     "follow_up": a.get("follow_up"), "can_follow_up": not a.get("follow_up") and await can_follow_up(t, actor)})
    s = await engine_settings()
    return {"days": days, "rows": rows, "open": sum(1 for r in rows if not r["follow_up"]),
            "rule": f"ratings ≤ {int(s.get('low_rating_max') or 2)} stars → Level 2 + owner told; one tap 'Called the store' logs the follow-up on the ticket and tells the requester"}


async def _board_full(actor: dict) -> bool:
    """Whole leaderboard: admins, directors / management, the IT head and the helpdesk leads (Level 2 / 3) — IT staff see their own rank."""
    from helpers.session_auth import actor_rank
    from routes.ticket_escalation import BOARD_ROLES
    from routes.ticket_setup import is_it_head
    eid = str(actor.get("employee_id") or "")
    if actor_rank(actor) >= 1000 or actor.get("is_admin") or eid == "007" or (actor.get("role") or "").lower() in BOARD_ROLES or await is_it_head(eid):
        return True
    return bool(await db.ticket_routing_settings.find_one({"$or": [{f"level_{n}.employee_id": eid} for n in (2, 3)]}, {"_id": 1}))


def _month_window(month: str) -> tuple:
    from datetime import datetime, timezone
    uae = timezone(timedelta(hours=4))
    now = datetime.now(uae)
    try:
        y, m = (int(x) for x in (month or f"{now.year}-{now.month}").split("-")[:2])
        start = datetime(y, m, 1, tzinfo=uae)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Month must look like 2026-11")
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=uae)
    return f"{y:04d}-{m:02d}", start.astimezone(timezone.utc), end.astimezone(timezone.utc)


@router.get("/escalation/rating-leaderboard")
async def rating_leaderboard(request: Request, month: str = ""):
    """pt.594 — monthly store-rating leaderboard per IT person (average stars, ratings, 5★ and low ratings)."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    eid = str(actor.get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    month, start, end = _month_window(month)
    low = int((await engine_settings()).get("low_rating_max") or 2)
    win = {"$gte": start, "$lt": end}
    q = {"store_rating": {"$gte": 1, "$lte": 5}, "is_test": {"$ne": True}, "ticket_id": {"$not": {"$regex": "^TEST-"}},
         "$or": [{"rated_at": win}, {"rated_at": {"$in": [None]}, "store_confirmed_at": win}, {"rated_at": {"$gte": start.isoformat(), "$lt": end.isoformat()}}]}
    agg = {}
    async for t in db.tickets.find(q, {"_id": 0, "store_rating": 1, "resolved_by": 1, "resolved_by_name": 1, "assigned_to": 1, "assigned_to_name": 1}):
        who = str(t.get("resolved_by") or t.get("assigned_to") or "")
        if not who:
            continue
        a = agg.setdefault(who, {"employee_id": who, "name": t.get("resolved_by_name") or t.get("assigned_to_name") or who, "rated": 0, "stars": 0, "five": 0, "low": 0})
        r = int(t["store_rating"])
        a["rated"] += 1
        a["stars"] += r
        a["five"] += r == 5
        a["low"] += r <= low
    names = {u["employee_id"]: u.get("name") async for u in db.users.find({"employee_id": {"$in": list(agg)}, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1, "name": 1})}
    rows = sorted(({**a, "name": names.get(k) or a["name"], "avg": round(a.pop("stars") / a["rated"], 2)} for k, a in agg.items() if k in names), key=lambda r: (-r["avg"], -r["rated"], r["name"]))
    for n, r in enumerate(rows):
        r["rank"] = n + 1 if n == 0 or (r["avg"], r["rated"]) != (rows[n - 1]["avg"], rows[n - 1]["rated"]) else rows[n - 1]["rank"]
    full = await _board_full(actor)
    mine = next((r for r in rows if r["employee_id"] == eid), None)
    return {"month": month, "full": full, "of": len(rows), "rows": rows if full else ([mine] if mine else []), "mine": mine, "low_max": low,
            "rule": "Average store rating for tickets confirmed in the month · ties go to the person with more ratings"}
