"""pt.639 — (1) Workload: how many open tickets each person of a department holds, per issue type (GET /api/ticket-workload).
Who sees it: HR / admins / holders of the Ticket Categories or Ticket Routing portal page → every department; a department's
Level 1, 2 and 3 people → their own departments; nobody else. Numbers and names only — no ticket contents.
(2) 'Spread the load' (POST /api/ticket-workload/{category}/spread): tickets nobody has started yet move from the busiest Level 1
person to the lightest until nobody holds 2 or more above anyone else — only for those who may save Ticket Routing."""
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from database import db
from routes.ticket_type_route import _active, away_until, dmy, level_1_ids, level_1_people

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ticket-workload", tags=["ticket-workload"])
PAGES = ("ticket-categories-mgmt", "ticket-routing")


async def _scope(request: Request) -> tuple:
    """→ (actor, departments the caller may see — None = all, may the caller spread the load)."""
    from helpers.session_auth import current_actor, require_admin
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    try:
        await require_admin(request, *PAGES)
        return actor, None, True
    except HTTPException as e:
        if e.status_code != 403:
            raise
    me = str(actor.get("employee_id") or "")
    live = {c["category_id"] async for c in db.ticket_categories.find({"is_active": {"$ne": False}}, {"_id": 0, "category_id": 1})}
    mine = {r["category"] async for r in db.ticket_routing_settings.find({"category": {"$in": sorted(live)}}, {"_id": 0})
            if me in level_1_ids(r) | {str((r.get(k) or {}).get("employee_id") or "") for k in ("level_2", "level_3")}}
    if not mine:
        raise HTTPException(status_code=403, detail="The workload view is for a department's Level 1, 2 and 3 people, HR and admins")
    return actor, mine, False


async def can_view(request: Request) -> bool:
    try:
        await _scope(request)
        return True
    except HTTPException:
        return False


def _role(eid: str, routing: dict, types: list) -> str:
    if eid in level_1_ids(routing):
        return "Level 1"
    for n in (2, 3):
        if eid == str((routing.get(f"level_{n}") or {}).get("employee_id") or ""):
            return f"Level {n}"
    if any((t.get("handler") or {}).get("employee_id") == eid for t in types):
        return "Issue type person"
    if any((t.get("backup") or {}).get("employee_id") == eid for t in types):
        return "Backup"
    return "Other"


@router.get("")
async def workload(request: Request):
    from routes.ticket_escalation import OPEN_FOR_ESCALATION
    _, mine, manage = await _scope(request)
    cats = [c async for c in db.ticket_categories.find({"is_active": {"$ne": False}, **({} if mine is None else {"category_id": {"$in": sorted(mine)}})},
                                                       {"_id": 0, "category_id": 1, "name": 1, "types": 1}).sort("name", 1)]
    routings = {r["category"]: r async for r in db.ticket_routing_settings.find({"category": {"$in": [c["category_id"] for c in cats]}}, {"_id": 0})}
    counts = {}
    async for r in db.tickets.aggregate([{"$match": {"category": {"$in": [c["category_id"] for c in cats]}, "status": {"$in": OPEN_FOR_ESCALATION}}},
                                         {"$group": {"_id": {"c": "$category", "p": "$assigned_to", "t": "$type_code", "new": {"$eq": ["$status", "assigned"]}},
                                                     "n": {"$sum": 1}, "name": {"$first": "$assigned_to_name"}, "type": {"$first": "$type_name"}}}]):
        counts.setdefault(r["_id"]["c"], []).append({"p": str(r["_id"].get("p") or ""), "t": r["_id"].get("t") or "", "new": bool(r["_id"].get("new")), "n": r["n"],
                                                     "name": r.get("name") or "", "type": r.get("type") or r["_id"].get("t") or ""})
    out = []
    for c in cats:
        cid, routing, types = c["category_id"], routings.get(c["category_id"]) or {}, c.get("types") or []
        tname = {t["code"]: t.get("name") or t["code"] for t in types}
        people, by_type, unassigned = {}, {}, 0

        def person(eid, name=""):
            p = people.setdefault(eid, {"employee_id": eid, "name": name or eid, "open": 0, "not_started": 0, "types": {}})
            if name and p["name"] == eid:
                p["name"] = name
            return p

        for p in level_1_people(routing):
            person(p["employee_id"], p["name"])
        for t in types:
            for k in ("handler", "backup"):
                if (t.get(k) or {}).get("employee_id"):
                    person(t[k]["employee_id"], t[k].get("name") or "")
        for r in counts.get(cid, []):
            if not r["p"]:
                unassigned += r["n"]
                continue
            p = person(r["p"], r["name"])
            p["open"] += r["n"]
            p["not_started"] += r["n"] if r["new"] else 0
            p["types"][r["t"]] = p["types"].get(r["t"], 0) + r["n"]
            bt = by_type.setdefault(r["t"], {"code": r["t"], "name": tname.get(r["t"]) or r["type"], "open": 0, "holders": {}})
            bt["open"] += r["n"]
            bt["holders"][r["p"]] = bt["holders"].get(r["p"], 0) + r["n"]
        rows = []
        for eid, p in people.items():
            away = await away_until(eid)
            rows.append({**p, "role": _role(eid, routing, types), "away_until": dmy(away) if away else None,
                         "types": sorted([{"code": k, "name": tname.get(k) or (by_type.get(k) or {}).get("name") or k, "n": n} for k, n in p["types"].items()], key=lambda x: -x["n"])})
        rows.sort(key=lambda r: (-r["open"], r["role"], r["name"]))
        lines = []
        for t in types:
            bt = by_type.pop(t["code"], None)
            if bt or t.get("handler") or t.get("backup"):
                lines.append({"code": t["code"], "name": t.get("name") or t["code"], "open": (bt or {}).get("open", 0), "goes_to": (t.get("handler") or {}).get("name") or "Level 1",
                              "backup": (t.get("backup") or {}).get("name"), "backup_hours": (t.get("backup_hours") or t.get("sla_hours")) if t.get("backup") else None,
                              "holders": [{"employee_id": k, "name": people[k]["name"], "n": n} for k, n in sorted(((bt or {}).get("holders") or {}).items(), key=lambda x: -x[1])]})
        lines += [{"code": bt["code"], "name": bt["name"], "open": bt["open"], "goes_to": "Level 1", "backup": None, "backup_hours": None,
                   "holders": [{"employee_id": k, "name": people[k]["name"], "n": n} for k, n in sorted(bt["holders"].items(), key=lambda x: -x[1])]} for bt in by_type.values()]
        lines.sort(key=lambda x: (-x["open"], x["name"]))
        l1 = level_1_people(routing)
        out.append({"category": cid, "name": c.get("name") or cid, "share_by": routing.get("share_by") or "fewest", "level_1": [p["name"] for p in l1],
                    "open": sum(r["open"] for r in rows) + unassigned, "unassigned": unassigned, "people": rows, "types": lines, "can_spread": bool(manage and len(l1) > 1)})
    return {"departments": out, "all_departments": mine is None, "can_manage": manage, "as_of": datetime.now(timezone.utc).isoformat()}


# ───────────────────────── 'Spread the load' ─────────────────────────
async def spread_plan(category: str) -> dict:
    from routes.ticket_escalation import OPEN_FOR_ESCALATION, clock_start
    from routes.ticket_handler_mail import acts
    routing = await db.ticket_routing_settings.find_one({"category": category}, {"_id": 0}) or {}
    people = [p for p in level_1_people(routing) if await _active(p["employee_id"])]
    if len(people) < 2:
        raise HTTPException(status_code=400, detail="Add a second Level 1 person for this department first (Ticket Routing) — there is nobody to share with")
    ids, names = [p["employee_id"] for p in people], {p["employee_id"]: p["name"] for p in people}
    here = [i for i in ids if not await away_until(i)]
    tickets = [t async for t in db.tickets.find({"category": category, "status": {"$in": OPEN_FOR_ESCALATION}, "assigned_to": {"$in": ids}},
                                                {"_id": 0, "attachments": 0, "setup_checklist": 0, "description": 0})]
    holder = {t["ticket_id"]: str(t["assigned_to"]) for t in tickets}
    # only a ticket nobody has started may move: still 'assigned', nothing done on it by its holder, not routed to a named person, not a store-chain / fixed-owner ticket
    free = {t["ticket_id"] for t in tickets if t.get("status") == "assigned" and not t.get("fixed_owner") and not (t.get("type_route") or {}).get("own")
            and t.get("store_flow") is None and not await acts(t)}
    before = {i: sum(1 for v in holder.values() if v == i) for i in ids}
    load, moves = dict(before), []
    while here:
        lo = min(here, key=lambda i: (load[i], ids.index(i)))
        givers = [i for i in ids if i != lo and any(holder[t["ticket_id"]] == i and t["ticket_id"] in free for t in tickets)]
        hi = max(givers, key=lambda i: (load[i], -ids.index(i))) if givers else None
        if hi is None or load[hi] - load[lo] < 2:
            break
        # the one that has waited longest moves first (an emergency before the rest)
        t = sorted([t for t in tickets if holder[t["ticket_id"]] == hi and t["ticket_id"] in free],
                   key=lambda t: (0 if t.get("emergency") else 1, clock_start(t) or datetime.now(timezone.utc)))[0]
        free.discard(t["ticket_id"])
        holder[t["ticket_id"]] = lo
        load[hi] -= 1
        load[lo] += 1
        moves.append({"ticket_id": t["ticket_id"], "title": t.get("title"), "type": t.get("type_name"), "emergency": bool(t.get("emergency")),
                      "from": {"employee_id": hi, "name": names[hi]}, "to": {"employee_id": lo, "name": names[lo]}})
    gap = max(load.values()) - min(load[i] for i in here) if here else 0
    rows = lambda ld: [{"employee_id": i, "name": names[i], "open": ld[i]} for i in ids]  # noqa: E731
    note = (f"{len(moves)} ticket{'' if len(moves) == 1 else 's'} moved" if moves else "Nothing to move" if gap >= 2 else "Already balanced — nothing to move") + \
           (f" · a gap of {gap} remains: the other tickets are already being worked on, or were sent to a named person, and stay where they are" if gap >= 2 else "") + \
           (f" · on leave today, so nothing is moved to them: {', '.join(names[i] for i in ids if i not in here)}" if here and len(here) < len(ids) else "") + \
           ("" if here else " · every Level 1 person is on leave today")
    return {"category": category, "moves": moves, "before": rows(before), "after": rows(load), "gap": gap if gap >= 2 else 0, "note": note}


@router.post("/{category}/spread")
async def spread(category: str, request: Request, dry_run: int = 0):
    from helpers.session_auth import require_admin
    from routes.ticket_escalation import _ping, _qa_to_real, ticket_link
    actor = await require_admin(request, "ticket-routing")
    plan = await spread_plan(category)
    plan["dry_run"] = bool(dry_run)
    if dry_run or not plan["moves"]:
        return plan
    now, by = datetime.now(timezone.utc), actor.get("name") or str(actor.get("employee_id"))
    done, got, gave = [], {}, {}
    for m in plan["moves"]:
        frm, to = m["from"], m["to"]
        reason = f"Load spread by {by} — {to['name']} had fewer open tickets than {frm['name']}"
        t = await db.tickets.find_one_and_update(
            {"ticket_id": m["ticket_id"], "assigned_to": frm["employee_id"], "status": "assigned"},
            {"$set": {"assigned_to": to["employee_id"], "assigned_to_name": to["name"], "assigned_by": str(actor.get("employee_id")), "assigned_at": now, "updated_at": now},
             "$push": {"escalation_history": {"level": 1, "employee_id": to["employee_id"], "employee_name": to["name"], "assigned_at": now.isoformat(), "reason": reason}}},
            projection={"_id": 0, "attachments": 0, "setup_checklist": 0})
        if not t:   # somebody picked it up in the meantime — it stays
            continue
        if str((t.get("type_route") or {}).get("handler_id") or "") == frm["employee_id"]:   # the line's backup now follows the new holder
            await db.tickets.update_one({"ticket_id": m["ticket_id"]}, {"$set": {"type_route.handler_id": to["employee_id"], "type_route.handler_name": to["name"]}})
        fresh = {**t, "assigned_to": to["employee_id"], "assigned_to_name": to["name"], "assigned_at": now}
        mail = ""
        if not await _qa_to_real(t, to["employee_id"]):
            try:   # the 'new ticket' e-mail (and its 24-hour reminders) now go to the new holder
                from routes.ticket_handler_mail import send_first
                mail = f" · e-mail: {await send_first(fresh, to['employee_id'])}"
            except Exception as e:  # noqa: BLE001
                logger.warning("[workload] e-mail for %s failed: %s", m["ticket_id"], e)
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": m["ticket_id"], "action": "reassigned", "old_value": frm["employee_id"], "new_value": to["employee_id"],
                                             "performed_by": str(actor.get("employee_id")), "performed_by_name": by,
                                             "details": f"Moved from {frm['name']} to {to['name']} — {reason}{mail}", "created_at": now})
        done.append(m)
        got.setdefault(to["employee_id"], []).append(m)
        gave.setdefault(frm["employee_id"], []).append(m)
    told = []
    for eid, ms in got.items():   # one note per person, not one per ticket
        ids = ", ".join(m["ticket_id"] for m in ms)
        n = f"{len(ms)} ticket{'' if len(ms) == 1 else 's'}"
        lead = f"{by} spread the open tickets between the Level 1 people — now with you: {ids}. Nobody had started them yet."
        told.append(await _ping(eid, f"🎫 {n} moved to you", lead, f"🎫 {n} moved to you | {lead} | Open: {ticket_link(ms[0]['ticket_id'])}", "ticket_assigned", ms[0]["ticket_id"]))
    for eid, ms in gave.items():
        ids = ", ".join(f"{m['ticket_id']} → {m['to']['name']}" for m in ms)
        told.append(await _ping(eid, f"{len(ms)} ticket{'' if len(ms) == 1 else 's'} moved from you", f"{by} spread the open tickets between the Level 1 people — no longer with you: {ids}.",
                                "", "ticket_load_spread", ms[0]["ticket_id"], whatsapp=False))
    after = await spread_plan(category)
    return {**plan, "moves": done, "after": after["before"], "note": f"{len(done)} ticket{'' if len(done) == 1 else 's'} moved" if done else "Nothing moved — the tickets were picked up in the meantime",
            "dry_run": False, "notified": told}
