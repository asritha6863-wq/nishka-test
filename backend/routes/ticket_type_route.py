"""pt.638 — a person per issue type. Portal → Ticket Categories → every issue type line has 'Goes to' (new tickets of that type go
to this person instead of the category's Level 1) and 'Backup' (gets the ticket when the first person has done nothing on it within
the line's SLA hours). Level 2 / Level 3 follow as before, counted from the moment the backup got the ticket. What applied when a
ticket was assigned is kept on it (`type_route`), so changing a line never moves a ticket that is already open.
pt.639 — (1) a line's own 'move to the backup after' hours (`backup_hours`; empty = its SLA hours); (2) away cover: a person on approved
leave today gets no new ticket — it goes straight to the line's backup, else to Level 1; (3) Level 1 can be several people who share the
new tickets (`level_1_more` + `share_by`: 'fewest' = whoever holds the fewest open tickets of the department, 'turns' = one after another)."""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import HTTPException

from database import db

logger = logging.getLogger(__name__)
CORE = ("code", "name", "priority", "sla_hours")
SHARE = {"fewest": "whoever has the fewest open tickets", "turns": "strict turns, one after another"}
MORE_MAX = 4
RULE = ("issue type lines with their own person (Ticket Categories): new tickets go to 'Goes to' instead of Level 1 · nothing done on it within the line's 'backup after' "
        "hours (empty = its SLA hours) → it moves to the line's backup (WhatsApp + app + e-mail) · Level 2 / 3 count from the moment the backup got it · a person on approved "
        "leave gets no new ticket (their backup, else Level 1) · several Level 1 people share the new tickets · payment-mode corrections keep their fixed owner")


async def _active(eid) -> Optional[dict]:
    eid = str(eid or "").strip()
    if not eid:
        return None
    return await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}, "status": {"$ne": "inactive"}}, {"_id": 0, "employee_id": 1, "name": 1})


def level_1_people(routing: Optional[dict]) -> List[dict]:
    """The Level 1 people of a department in the order they were entered → [{employee_id, name}] (the first one is `level_1`)."""
    r, out, seen = routing or {}, [], set()
    for p in [r.get("level_1") or {}, *(r.get("level_1_more") or [])]:
        eid = str(p.get("employee_id") or "")
        if eid and eid not in seen:
            seen.add(eid)
            out.append({"employee_id": eid, "name": p.get("employee_name") or eid})
    return out


def level_1_ids(routing: Optional[dict]) -> set:
    return {p["employee_id"] for p in level_1_people(routing)}


def dmy(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


async def away_until(eid) -> Optional[str]:
    """The last day (YYYY-MM-DD) of an approved leave that covers today (UAE) — None when the person is at work."""
    from helpers.uae_date import uae_now
    today = uae_now().date().isoformat()
    lv = await db.leave_requests.find_one({"employee_id": str(eid), "status": "approved", "start_date": {"$lte": today}, "end_date": {"$gte": today}},
                                          {"_id": 0, "end_date": 1}, sort=[("end_date", -1)])
    return str(lv["end_date"])[:10] if lv else None


async def open_load(category: str, ids: List[str]) -> dict:
    """How many open tickets of the department each of these people holds now."""
    from routes.ticket_escalation import OPEN_FOR_ESCALATION
    load = {i: 0 for i in ids}
    async for r in db.tickets.aggregate([{"$match": {"category": category, "status": {"$in": OPEN_FOR_ESCALATION}, "assigned_to": {"$in": list(ids)}}},
                                         {"$group": {"_id": "$assigned_to", "n": {"$sum": 1}}}]):
        load[r["_id"]] = r["n"]
    return load


async def level_1_pick(routing: Optional[dict], commit: bool = False) -> dict:
    """Who of the department's Level 1 people gets the next ticket → {employee_id, name[, note]}; {} when no Level 1 is set.
    One person: that person, as always. Several: people on approved leave are skipped (all on leave → the first person), then
    `share_by` decides. `commit` — a ticket is really being assigned (moves the turn on)."""
    routing = routing or {}
    everyone = level_1_people(routing)
    if len(everyone) < 2:
        return dict(everyone[0]) if everyone else {}
    people = [p for p in everyone if await _active(p["employee_id"])] or everyone[:1]
    ids = [p["employee_id"] for p in people]
    away = {i: await away_until(i) for i in ids}
    if all(away.values()):
        return {**people[0], "note": f"All {len(people)} Level 1 people are on leave — it stays with {people[0]['name']}"} if len(people) > 1 else dict(people[0])
    if (routing.get("share_by") or "fewest") == "turns":
        last = str(routing.get("turn_last") or "")
        at = ids.index(last) + 1 if last in ids else 0
        pick = next(p for p in people[at:] + people[:at] if not away[p["employee_id"]])
        why = "next in turn"
        if commit:
            await db.ticket_routing_settings.update_one({"category": routing.get("category")}, {"$set": {"turn_last": pick["employee_id"]}})
    else:
        here = [p for p in people if not away[p["employee_id"]]]
        load = await open_load(routing.get("category"), [p["employee_id"] for p in here])
        pick = min(here, key=lambda p: (load[p["employee_id"]], ids.index(p["employee_id"])))
        why = f"fewest open tickets ({load[pick['employee_id']]})"
    out = [f"{p['name']} is on leave until {dmy(away[p['employee_id']])}" for p in people if away[p["employee_id"]]]
    return {**pick, "note": f"Shared between {len(people)} Level 1 people — {why}" + (f" · {'; '.join(out)}" if out else "")} if len(people) > 1 else dict(pick)


async def level_1_person(routing: Optional[dict], ticket: Optional[dict] = None) -> dict:
    """For tickets other screens raise straight into a department (new-joiner / purchase set-up, asset damage): the Level 1 person who
    gets this one, in the shape of `routing.level_1` → {employee_id, employee_name} ({} when no Level 1 is set).
    A ticket that already reached somebody keeps that person (no second pick)."""
    if ticket and ticket.get("assigned_to") and ticket.get("status") not in ("pending_approval", "open"):
        return {"employee_id": ticket["assigned_to"], "employee_name": ticket.get("assigned_to_name") or ""}
    p = await level_1_pick(routing, commit=True)
    return {"employee_id": p["employee_id"], "employee_name": p.get("name") or ""} if p else {}


async def with_people(incoming: List[dict], old: Optional[List[dict]]) -> List[dict]:
    """The issue type lines as they are saved: what a line already carries (its flags, its persons) stays unless the editor sends it.
    `handler_id` / `backup_id`: None = leave as it is · '' = nobody · an employee ID = that person (must be on the active staff list).
    `backup_hours`: None = leave as it is · 0 = the line's SLA hours · a number = the backup gets it after that many hours."""
    was = {t.get("code"): t for t in old or []}
    out = []
    for t in incoming:
        ids = {k: t.pop(f"{k}_id", None) for k in ("handler", "backup")}
        hours = t.pop("backup_hours", None)
        line = {**{k: v for k, v in (was.get(t["code"]) or {}).items() if k not in CORE}, **t}
        if hours is not None:
            if not 0 <= float(hours) <= 720:
                raise HTTPException(status_code=400, detail=f"{t['code']}: 'backup after' must be between 0 and 720 hours (empty = the line's SLA hours)")
            line.pop("backup_hours", None)
            if float(hours) > 0:
                line["backup_hours"] = round(float(hours), 2)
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


async def first_person(line: Optional[dict], routing: Optional[dict], emergency: bool = False, commit: bool = False, category: Optional[str] = None) -> dict:
    """Who a ticket of this issue type goes to now → {employee_id, name, route, group[, note]}; `route` is kept on the ticket (`type_route`)
    when the line has its own person or a backup (or someone is being covered), else None. `note` — why it went there (shared / cover).
    `commit` — the ticket is really being assigned (not only planned).
    Service Desk: with no own person, the category's support group (round-robin over members who are available) comes before Level 1."""
    from routes.ticket_escalation import EMERGENCY_HOURS
    line = line or {}
    own = await _active((line.get("handler") or {}).get("employee_id"))
    bk = await _active((line.get("backup") or {}).get("employee_id"))
    cover = None
    if own:
        until = await away_until(own["employee_id"])
        if until:   # away cover — straight to the line's backup; no backup (or the backup is away too) → Level 1
            cover = {"employee_id": own["employee_id"], "name": own.get("name") or own["employee_id"], "until": until}
            own = bk if bk and bk["employee_id"] != own["employee_id"] and not await away_until(bk["employee_id"]) else None
            bk = None
    picked = None
    if not own and category:
        from routes.service_desk import pick_from_group
        try:
            picked = await pick_from_group(category, dry_run=not commit)
        except Exception as e:  # noqa: BLE001 — a group problem must never stop a ticket; Level 1 takes it
            logger.warning("[service-desk] round-robin failed for %s: %s", category, e)
    group = (picked or {}).get("group")
    if own:
        eid, name, note = own["employee_id"], own.get("name") or own["employee_id"], None
    elif picked:
        eid, name, note = picked["employee_id"], picked["name"], f"Support group {group['name']} — next available member in turn"
    else:
        l1 = await level_1_pick(routing, commit)
        eid, name, note = l1.get("employee_id"), l1.get("name") or "", l1.get("note")
    if not eid:
        return {"employee_id": None, "name": None, "route": None, "group": None}
    if cover:
        note = " · ".join(x for x in [f"{cover['name']} is on leave until {dmy(cover['until'])} — this ticket came to {name} instead", note] if x)
    bk = bk if bk and bk["employee_id"] != eid else None
    out = {"employee_id": eid, "name": name, "route": None, "group": group, **({"note": note} if note else {})}
    if own or bk or cover:
        hours = float(line.get("backup_hours") or line.get("sla_hours") or 24)
        out["route"] = {"type_code": line.get("code"), "handler_id": eid, "handler_name": name, "own": bool(own), "backup_id": bk["employee_id"] if bk else None,
                        "backup_name": (bk.get("name") or bk["employee_id"]) if bk else None, "after_hours": min(hours, EMERGENCY_HOURS) if emergency else hours, "backup_at": None,
                        **({"cover_for": cover} if cover else {})}
    return out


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
    if not _ahead(t) or not start or await acts(t) or not await _active(t["type_route"]["backup_id"]) or await away_until(t["type_route"]["backup_id"]):
        return None   # also: a backup who is on leave today is not handed the ticket (Level 2 / 3 follow by their days)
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
