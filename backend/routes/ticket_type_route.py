"""pt.638 — a person per issue type. Portal → Ticket Categories → every issue type line has 'Goes to' (new tickets of that type go
to this person instead of the category's Level 1) and 'Backup' (gets the ticket when the first person has done nothing on it within
the line's SLA hours). Level 2 / Level 3 follow as before, counted from the moment the backup got the ticket. What applied when a
ticket was assigned is kept on it (`type_route`), so changing a line never moves a ticket that is already open."""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import HTTPException

from database import db

logger = logging.getLogger(__name__)
CORE = ("code", "name", "priority", "sla_hours")
RULE = ("issue type lines with their own person (Ticket Categories): new tickets go to 'Goes to' instead of Level 1 · nothing done on it within the line's SLA hours → "
        "it moves to the line's backup (WhatsApp + app + e-mail) · Level 2 / 3 count from the moment the backup got it · payment-mode corrections keep their fixed owner")


async def _active(eid) -> Optional[dict]:
    eid = str(eid or "").strip()
    if not eid:
        return None
    return await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}, "status": {"$ne": "inactive"}}, {"_id": 0, "employee_id": 1, "name": 1})


async def with_people(incoming: List[dict], old: Optional[List[dict]]) -> List[dict]:
    """The issue type lines as they are saved: what a line already carries (its flags, its persons) stays unless the editor sends it.
    `handler_id` / `backup_id`: None = leave as it is · '' = nobody · an employee ID = that person (must be on the active staff list)."""
    was = {t.get("code"): t for t in old or []}
    out = []
    for t in incoming:
        ids = {k: t.pop(f"{k}_id", None) for k in ("handler", "backup")}
        line = {**{k: v for k, v in (was.get(t["code"]) or {}).items() if k not in CORE}, **t}
        for k, eid in ids.items():
            if eid is None:
                continue
            if not str(eid).strip():
                line.pop(k, None)
                continue
            u = await _active(eid)
            if not u:
                raise HTTPException(status_code=400, detail=f"{t['code']}: employee {str(eid).strip()} is not on the active staff list — pick the person from the list")
            line[k] = {"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"]}
        if (line.get("backup") or {}).get("employee_id") and line["backup"]["employee_id"] == (line.get("handler") or {}).get("employee_id"):
            raise HTTPException(status_code=400, detail=f"{t['code']}: the backup must be a different person from 'Goes to'")
        out.append(line)
    return out


async def type_line(category: str, code: str) -> dict:
    c = await db.ticket_categories.find_one({"category_id": category, "types.code": code}, {"_id": 0, "types": 1}) or {}
    return next((t for t in c.get("types") or [] if t.get("code") == code), {})


async def own_person(category: str, code: str) -> str:
    """The employee ID under 'Goes to' on this line — '' when nobody is set or the person has left."""
    u = await _active(((await type_line(category, code)).get("handler") or {}).get("employee_id"))
    return u["employee_id"] if u else ""


async def first_person(line: Optional[dict], routing: Optional[dict], emergency: bool = False) -> dict:
    """Who a ticket of this issue type goes to now → {employee_id, name, route}; `route` is kept on the ticket (`type_route`)
    when the line has its own person or a backup, else None."""
    from routes.ticket_escalation import EMERGENCY_HOURS
    line, l1 = line or {}, (routing or {}).get("level_1") or {}
    own = await _active((line.get("handler") or {}).get("employee_id"))
    eid = own["employee_id"] if own else str(l1.get("employee_id") or "")
    name = (own.get("name") or eid) if own else (l1.get("employee_name") or "")
    if not eid:
        return {"employee_id": None, "name": None, "route": None}
    bk = await _active((line.get("backup") or {}).get("employee_id"))
    bk = bk if bk and bk["employee_id"] != eid else None
    if not own and not bk:
        return {"employee_id": eid, "name": name, "route": None}
    hours = float(line.get("sla_hours") or 24)
    return {"employee_id": eid, "name": name,
            "route": {"type_code": line.get("code"), "handler_id": eid, "handler_name": name, "own": bool(own), "backup_id": bk["employee_id"] if bk else None,
                      "backup_name": (bk.get("name") or bk["employee_id"]) if bk else None, "after_hours": min(hours, EMERGENCY_HOURS) if emergency else hours, "backup_at": None}}


def _ahead(t: dict) -> bool:
    from routes.ticket_escalation import OPEN_FOR_ESCALATION
    r = t.get("type_route") or {}
    return bool(r.get("backup_id") and not r.get("backup_at") and not t.get("fixed_owner") and t.get("status") in OPEN_FOR_ESCALATION
                and str(t.get("assigned_to") or "") == str(r.get("handler_id") or ""))


async def backup_due(t: dict) -> Optional[datetime]:
    """When the backup gets this ticket if its first person still has done nothing on it — None when that step is not (or no longer) ahead."""
    from routes.ticket_escalation import clock_start
    from routes.ticket_handler_mail import acts
    start = clock_start(t)
    if not _ahead(t) or not start or await acts(t) or not await _active(t["type_route"]["backup_id"]):
        return None
    return start + timedelta(hours=float(t["type_route"].get("after_hours") or 24))


async def run_backup_handover(force: bool = False, dry_run: bool = False, requested_by: str = "", only: Optional[str] = None) -> dict:
    """Hourly, in the escalation window: an open ticket whose first person has done nothing on it within the hours of its issue type
    line moves to the line's backup — the backup gets WhatsApp + app + e-mail, the first person and the requester are told in the app."""
    from routes.ticket_escalation import LOG, OPEN_FOR_ESCALATION, UAE, _ddmm, _ping, _qa_to_real, _summary, engine_settings, mail_said, ticket_link, tracker
    now = datetime.now(timezone.utc)
    s = await engine_settings()
    if not force and not (int(s["esc_start"]) <= (now + UAE).hour < int(s["esc_end"])):
        return {"skipped": True, "reason": f"outside {int(s['esc_start']):02d}:00–{int(s['esc_end']):02d}:00 UAE", "moved": 0}
    q = {"status": {"$in": OPEN_FOR_ESCALATION}, "type_route.backup_id": {"$nin": [None, ""]}, "type_route.backup_at": None, **({"ticket_id": only} if only else {})}
    results, moved = [], 0
    async for t in db.tickets.find(q, {"_id": 0, "attachments": 0, "setup_checklist": 0}):
        r, tid = t["type_route"], t["ticket_id"]
        due = await backup_due(t)
        base = {"ticket_id": tid, "type": t.get("type_name"), "from": r.get("handler_name"), "to": r.get("backup_name"), "due_ddmm": _ddmm(due) if due else None}
        if not due or due > now:
            results.append({**base, "action": "none"})
            continue
        if dry_run:
            results.append({**base, "action": "would_move"})
            continue
        hours, first, bk = float(r.get("after_hours") or 24), r.get("handler_name") or "The first person", r.get("backup_name") or r["backup_id"]
        reason = f"{first} had not started it within {hours:g} hour{'' if hours == 1 else 's'}"
        hop = {"level": 1, "employee_id": r["backup_id"], "employee_name": bk, "assigned_at": now.isoformat(), "backup_for": r.get("handler_id"), "reason": reason}
        claimed = await db.tickets.find_one_and_update(
            {"ticket_id": tid, "assigned_to": r["handler_id"], "type_route.backup_at": None, "status": {"$in": OPEN_FOR_ESCALATION}},
            {"$set": {"assigned_to": r["backup_id"], "assigned_to_name": bk, "assigned_by": "system", "assigned_at": now, "updated_at": now, "type_route.backup_at": now.isoformat()},
             "$push": {"escalation_history": hop}})
        if not claimed:
            continue
        fresh = {**t, "assigned_to": r["backup_id"], "assigned_to_name": bk, "assigned_at": now}
        lead = f"{reason} — you are the backup for '{t.get('type_name')}', so it is with you now. Raised by {t.get('created_by_name')}. {t.get('title')}."
        rows = [await _ping(r["backup_id"], f"🎫 Moved to you · {tid}", lead, f"🎫 Ticket moved to you (backup) · {_summary(t)} | {lead} | Open: {ticket_link(tid)}", "ticket_assigned", tid)]
        if not await _qa_to_real(t, r["backup_id"]):
            try:
                from routes.ticket_handler_mail import send_first
                rows[0]["email"] = await send_first(fresh, r["backup_id"], rows[0].get("whatsapp"))
            except Exception as e:  # noqa: BLE001
                logger.warning("[type-route] backup e-mail for %s failed: %s", tid, e)
        rows.append(await _ping(r["handler_id"], f"{tid} moved to {bk}", f"You had not started it within {hours:g} h — {bk}, the backup for '{t.get('type_name')}', has it now.",
                                "", "ticket_backup_moved", tid, whatsapp=False))
        if str(t.get("created_by") or "") not in (str(r["backup_id"]), str(r["handler_id"])):
            rows += await tracker(fresh, f"{tid} is now with {bk}", f"{first} had not started your ticket in time, so it moved to {bk}.", "ticket_backup_moved", whatsapp=False)
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "backup_assigned", "old_value": r["handler_id"], "new_value": r["backup_id"],
                                             "performed_by": requested_by or "system", "performed_by_name": "Nishka One",
                                             "details": f"Moved to {bk} (backup for this issue type): {reason}.{mail_said(rows[0])}", "created_at": now})
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "backup", **base, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": rows})
        moved += 1
        results.append({**base, "action": "moved", "notified": rows})
    return {"checked": len(results), "moved": moved, "dry_run": dry_run, "ran_at": now.isoformat(), "results": results}
