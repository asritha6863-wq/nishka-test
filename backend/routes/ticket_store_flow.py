"""pt.506 — Store IT / Finance / Marketing tickets: staff → store manager → store director → department, e-mail + WhatsApp.

Staff ticket → store manager → store director (no director → the store's cluster director → else straight on) → department.
The manager's own ticket (or one he raises for a colleague) → director → department; the director's → department at once.
On arrival: IT → Mansur, Finance → Bimal, Marketing → Keerthi (e-mail + WhatsApp). Still open 3 days after the director's
approval (Sundays not counted) → Tharique; after 5 days → Javeed. These replace the Ticket Routing Level 2 / 3 hops for these
tickets. Updates go to the raiser only. QA test tickets never reach real people.
pt.507 — departments, first contacts, escalation steps and the Sunday rule are editable in the portal (Store Ticket
Escalation; admins + 007), stored in `ticket_store_flow_settings`; every approver gets one-tap WhatsApp links."""
import copy
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from html import escape
from typing import List, Optional

from fastapi import HTTPException

from database import db
from helpers.branch_scope import normalize_branch

logger = logging.getLogger(__name__)
SETTINGS = "ticket_store_flow_settings"
DEFAULTS = {
    "categories": ["it_hardware", "finance", "marketing"],
    "arrival_ids": {"it_hardware": ["019"], "finance": ["081"], "marketing": ["064"]},
    "escalation": [{"after_days": 3, "ids": ["107"]}, {"after_days": 5, "ids": ["007"]}],
    "skip_sundays": True,
}
EDITOR_IDS = {"007"}  # pt.507 — plus admins (rank ≥ 1000)
_LIVE: dict = {}  # last loaded settings (+ names) for the sync plan strip
SKIP_ROLES = {"coo", "md", "chairman", "superadmin", "hr"}
DIRECTOR_ROLES = {"director", "cluster_director", "zonal_director"}
OPEN = ["open", "approved", "assigned", "in_progress", "waiting_user", "escalated"]
UAE = timedelta(hours=4)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def step_ids(rule: dict, category: str) -> List[str]:
    """pt.589 — a step's people for this department: its own pick (by_category) when set, else the step's shared people."""
    return [str(i) for i in ((rule.get("by_category") or {}).get(category or "") or rule.get("ids") or [])]


def _dt(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def work_days(start: datetime, now: datetime, skip_sundays: bool = True) -> int:
    """Whole days since `start` (UAE calendar dates), Sundays not counted unless skip_sundays is off."""
    d, end, n = (start + UAE).date(), (now + UAE).date(), 0
    while d < end:
        d += timedelta(days=1)
        n += not (skip_sundays and d.weekday() == 6)
    return n


def due_on(start: datetime, days: int, skip_sundays: bool = True) -> date:
    """The UAE date on which `days` counted days have passed since `start`."""
    d, n = (start + UAE).date(), 0
    while n < days:
        d += timedelta(days=1)
        n += not (skip_sundays and d.weekday() == 6)
    return d


async def get_settings() -> dict:
    """Saved settings over the defaults, with `names` {employee_id: name} for everyone named and `meta` (who saved last)."""
    doc = await db[SETTINGS].find_one({"key": "main"}, {"_id": 0}) or {}
    s = {k: copy.deepcopy(doc[k] if doc.get(k) is not None else v) for k, v in DEFAULTS.items()}
    ids = ({str(i) for r in s["escalation"] for i in r["ids"]} | {str(i) for v in s["arrival_ids"].values() for i in v}
           | {str(i) for r in s["escalation"] for v in (r.get("by_category") or {}).values() for i in v})
    s["names"] = {u["employee_id"]: u.get("name") or u["employee_id"] async for u in db.users.find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1})}
    s["meta"] = {k: doc.get(k) for k in ("updated_at", "updated_by", "updated_by_name")}
    _LIVE.clear()
    _LIVE.update(s)
    return s


async def can_edit(actor: dict) -> bool:
    from helpers.session_auth import actor_rank
    return actor_rank(actor) >= 1000 or str(actor.get("employee_id") or "") in EDITOR_IDS


async def save_settings(body: dict, actor: dict) -> dict:
    """Validate and store the portal's Store Ticket Escalation settings (admins + 007 only)."""
    from routes.tickets import get_categories_from_db
    if not await can_edit(actor):
        raise HTTPException(status_code=403, detail="Only admins and Javeed can change the store ticket escalation settings")
    known = set((await get_categories_from_db()).keys())

    def lst(v, what: str) -> list:
        if v is None:
            return []
        if not isinstance(v, list):
            raise HTTPException(status_code=400, detail=f"{what} must be a list")
        return v
    cats = [c for c in dict.fromkeys(str(x) for x in lst(body.get("categories"), "categories"))]
    bad = [c for c in cats if c not in known]
    if bad:
        raise HTTPException(status_code=400, detail=f"Unknown ticket category: {', '.join(bad)}")
    arrival = body.get("arrival_ids") or {}
    if not isinstance(arrival, dict):
        raise HTTPException(status_code=400, detail="arrival_ids must be {category: [employee ids]}")

    async def people(ids, what: str, need: bool) -> List[str]:
        ids = [i for i in dict.fromkeys(str(x).strip() for x in lst(ids, what)) if i]
        if need and not ids:
            raise HTTPException(status_code=400, detail=f"{what}: pick at least one person")
        if len(ids) > 5:
            raise HTTPException(status_code=400, detail=f"{what}: at most 5 people")
        found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})}
        missing = [i for i in ids if i not in found]
        if missing:
            raise HTTPException(status_code=400, detail=f"{what}: no active employee {', '.join(missing)}")
        return ids

    def days_of(r) -> int:
        try:
            return int(r.get("after_days"))
        except (AttributeError, TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Every escalation step needs a whole number of days")
    first = {c: await people(arrival.get(c), f"First contact for {c}", False) for c in cats}
    rules, last = [], 0
    raw_rules = sorted(lst(body.get("escalation"), "escalation"), key=days_of)
    if len(raw_rules) > 4:
        raise HTTPException(status_code=400, detail="At most 4 escalation steps")
    for r in raw_rules:
        d = days_of(r)
        if not 1 <= d <= 30 or d == last:
            raise HTTPException(status_code=400, detail="Escalation days must be 1–30 and different for every step")
        by_cat = r.get("by_category") or {}
        if not isinstance(by_cat, dict):
            raise HTTPException(status_code=400, detail="by_category must be {category: [employee ids]}")
        own = {}   # pt.589 — a different person per department for this step (blank → the shared people)
        for c in cats:
            picked = await people(by_cat.get(c), f"Escalation after {d} days for {c}", False)
            if picked:
                own[c] = picked
        rules.append({"after_days": d, "ids": await people(r.get("ids"), f"Escalation after {d} days", True), "by_category": own})
        last = d
    doc = {"categories": cats, "arrival_ids": first, "escalation": rules, "skip_sundays": bool(body.get("skip_sundays", True)),
           "updated_at": _now().isoformat(), "updated_by": str(actor.get("employee_id") or ""), "updated_by_name": actor.get("name") or ""}
    await db[SETTINGS].update_one({"key": "main"}, {"$set": doc, "$setOnInsert": {"key": "main"}}, upsert=True)
    return await get_settings()


async def _names(ids: List[str]) -> str:
    rows = {u["employee_id"]: u.get("name") or u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1})}
    return ", ".join(rows.get(i, i) for i in ids)


async def _cluster_director(store: str, test: bool) -> Optional[dict]:
    q = {"role": "cluster_director", "is_active": {"$ne": False}, "is_test_account": True if test else {"$ne": True}}
    async for u in db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "assigned_branches": 1}):
        if store in {normalize_branch(x) for x in [u.get("branch_id"), *(u.get("assigned_branches") or [])] if x}:
            return {"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "cluster": True}
    return None


async def _store_heads(store: str, test: bool) -> tuple:
    """(manager, director) as {employee_id, name}; no director → the cluster director of that store. QA creators get QA heads only."""
    if test:
        heads = {}
        async for u in db.users.find({"is_test_account": True, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1}):
            if normalize_branch(u.get("branch_id") or "") == store:
                r = (u.get("role") or "").lower()
                key = "director" if r in DIRECTOR_ROLES else "manager" if r == "manager" else None
                if key and key not in heads:
                    heads[key] = {"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"]}
        return heads.get("manager"), heads.get("director") or await _cluster_director(store, True)
    b = await db.branches.find_one({"branch_id": store}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
    out = []
    for eid in (b.get("manager_id"), b.get("director_id")):
        u = await db.users.find_one({"employee_id": str(eid), "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1}) if eid else None
        out.append({"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"]} if u else None)
    return out[0], out[1] or await _cluster_director(store, False)


async def plan(creator: dict, store_id: str, category: str) -> Optional[dict]:
    """The approval chain for a store ticket, or None when this flow does not apply (HO ticket, other category, top roles)."""
    s = await get_settings()
    store = normalize_branch(store_id or "")
    role = (creator.get("role") or "").lower()
    if category not in s["categories"] or not store or store == "HO" or role in SKIP_ROLES or creator.get("is_admin"):
        return None
    cid = str(creator.get("employee_id"))
    test = bool(creator.get("is_test_account"))
    mgr, dr = await _store_heads(store, test)
    own = normalize_branch(creator.get("branch_id") or "")
    assigned = {normalize_branch(x) for x in (creator.get("assigned_branches") or []) if x}
    is_dir = bool(dr and dr["employee_id"] == cid) or (role in DIRECTOR_ROLES and (own == store or store in assigned))
    is_mgr = bool(mgr and mgr["employee_id"] == cid)
    if not (own == store or is_dir or is_mgr):
        return None
    steps = []
    if not is_dir:
        if mgr and not is_mgr:
            steps.append({"role": "manager", "label": "Store manager", "employee_id": mgr["employee_id"], "name": mgr["name"]})
        if dr and dr["employee_id"] != cid:
            steps.append({"role": "director", "label": "Cluster director" if dr.get("cluster") else "Store director", "employee_id": dr["employee_id"], "name": dr["name"]})
    for st in steps:
        st.update(state="waiting", at=None, by=None, by_name=None, note=None)
    first = [str(x) for x in s["arrival_ids"].get(category) or []]
    return {"steps": steps, "current": 0 if steps else None, "direct": not steps, "raised_by_role": "director" if is_dir else "manager" if is_mgr else "staff",
            "test": test, "dept_at": None, "emails": [], "first": {"ids": first, "names": await _names(first)}}


async def _can_override(actor_id: str) -> bool:
    from helpers.session_auth import actor_rank
    u = await db.users.find_one({"employee_id": str(actor_id)}, {"_id": 0}) or {}
    return actor_rank(u) >= 1000 or str(actor_id) == "007"


async def _current(ticket: dict, actor_id: str) -> Optional[tuple]:
    sf = ticket.get("store_flow") or {}
    i = sf.get("current")
    if not sf.get("steps") or i is None:
        return None
    step = sf["steps"][i]
    override = str(actor_id) != step["employee_id"]
    if override and not await _can_override(actor_id):
        raise HTTPException(status_code=403, detail=f"Waiting for {step['name']} ({step['label'].lower()}) to approve this ticket")
    actor = await db.users.find_one({"employee_id": str(actor_id)}, {"_id": 0, "name": 1}) or {}
    return sf, i, step, override, actor.get("name") or str(actor_id)


async def advance(ticket: dict, actor_id: str) -> Optional[dict]:
    """Approve the current step. {'done': False, 'next': step} while another approver is due, {'done': True} on the last
    step (the caller then hands the ticket to the department), None for tickets outside this flow."""
    cur = await _current(ticket, actor_id)
    if not cur:
        return None
    sf, i, step, override, actor_name = cur
    now = _now()
    tid = ticket["ticket_id"]
    upd = {f"store_flow.steps.{i}.state": "approved", f"store_flow.steps.{i}.at": now.isoformat(), f"store_flow.steps.{i}.by": str(actor_id),
           f"store_flow.steps.{i}.by_name": actor_name + (" (on behalf)" if override else ""), "updated_at": now}
    if i + 1 >= len(sf["steps"]):
        upd["store_flow.current"] = None
        await db.tickets.update_one({"ticket_id": tid}, {"$set": upd})
        return {"done": True}
    await db.approval_requests.update_many({"kind": "ticket", "ref": tid, "employee_id": {"$in": list({str(actor_id), str(step.get("employee_id") or "")})}, "open": True},
                                           {"$set": {"open": False, "closed_at": now}})   # pt.596 — the step is done: no reminders for it any more
    nxt = sf["steps"][i + 1]
    upd.update({"store_flow.current": i + 1, "pending_approval_by": nxt["employee_id"], "pending_approval_by_name": nxt["name"]})
    await db.tickets.update_one({"ticket_id": tid}, {"$set": upd})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "approved_step", "old_value": "pending_approval", "new_value": "pending_approval",
                                         "performed_by": str(actor_id), "performed_by_name": actor_name, "created_at": now,
                                         "details": f"{step['label']} approval by {actor_name} — now with {nxt['name']} ({nxt['label'].lower()})"})
    try:
        from routes.ticket_escalation import notify_approver, tracker
        fresh = {**ticket, "pending_approval_by": nxt["employee_id"], "pending_approval_by_name": nxt["name"], "store_flow": {**sf, "current": i + 1}}
        dept = ticket.get("routed_to_department") or "the department"
        lead = f"{ticket.get('created_by_name')} raised '{ticket.get('title')}'. Approved by {actor_name} ({step['label'].lower()}) — it waits for your approval before it goes to {dept}."
        await notify_approver(fresh, nxt["employee_id"], lead=lead)
        await tracker(fresh, f"✅ {tid} approved by {actor_name}", f"{step['label']} approved — now waiting for {nxt['name']} ({nxt['label'].lower()}).", "ticket_approved", whatsapp=False)
    except Exception as e:  # noqa: BLE001
        logger.warning("[store-flow] next-approver ping failed: %s", e)
    return {"done": False, "next": nxt, "message": f"Approved — now waiting for {nxt['name']} ({nxt['label'].lower()})"}


async def mark_rejected(ticket: dict, actor_id: str, reason: str) -> None:
    cur = await _current(ticket, actor_id)
    if not cur:
        return
    _, i, _, override, actor_name = cur
    await db.tickets.update_one({"ticket_id": ticket["ticket_id"]}, {"$set": {f"store_flow.steps.{i}.state": "rejected", f"store_flow.steps.{i}.at": _now().isoformat(),
                                                                              f"store_flow.steps.{i}.by": str(actor_id), f"store_flow.steps.{i}.by_name": actor_name + (" (on behalf)" if override else ""),
                                                                              f"store_flow.steps.{i}.note": reason, "store_flow.current": None}})


def plan_steps(ticket: dict, closed: bool) -> list:
    """Escalation dates for the requester's plan strip, from the live settings (Sundays skipped when set)."""
    sf = ticket.get("store_flow") or {}
    start = _dt(sf.get("dept_at"))
    if not start:
        return []
    s = _LIVE or DEFAULTS
    names = s.get("names") or {}
    sent = {e.get("kind") for e in sf.get("emails") or []}
    out = []
    for r in sorted(s["escalation"], key=lambda r: int(r["after_days"])):
        d = int(r["after_days"])
        k = f"day{d}"
        who = ", ".join(names.get(i, i) for i in step_ids(r, ticket.get("category")))
        out.append({"key": f"store_{k}", "label": f"Escalated after {d} days", "who": who, "days": d, "on": due_on(start, d, s.get("skip_sundays", True)).strftime("%d/%m/%Y"),
                    "done": k in sent, "skipped": closed and k not in sent})
    return out


# ───────────────────────── e-mail + WhatsApp ─────────────────────────
def _when(v) -> str:
    d = _dt(v)
    return (d + UAE).strftime("%d/%m/%Y %H:%M") if d else ""


def _html(t: dict, heading: str, note: str = "") -> str:
    from routes.ticket_escalation import ticket_link
    sf = t.get("store_flow") or {}
    chain = " → ".join(f"{s['label']}: {s.get('by_name') or s['name']} ({'approved ' + _when(s['at']) if s.get('state') == 'approved' else s.get('state')})" for s in sf.get("steps") or []) or "Raised by the store director — no approval needed"
    fe = t.get("for_employee") or {}
    rows = [("Ticket", t.get("ticket_id")), ("Store", t.get("store_name") or t.get("store_id")), ("Type", t.get("type_name")), ("Priority", str(t.get("priority") or "").upper()),
            ("Raised by", f"{t.get('created_by_name')} · {_when(t.get('created_at'))}"), ("For", fe.get("name") if fe.get("employee_id") and fe.get("employee_id") != t.get("created_by") else None),
            ("Approvals", chain), ("Assigned to", t.get("assigned_to_name")), ("Title", t.get("title")), ("Details", t.get("description"))]
    body = "".join(f"<tr><td style='padding:6px 10px;color:#64748b;vertical-align:top;white-space:nowrap'>{escape(k)}</td><td style='padding:6px 10px;color:#1E293B'>{escape(str(v)).replace(chr(10), '<br>')}</td></tr>" for k, v in rows if v)
    return (f"<div style='font-family:Segoe UI,Arial,sans-serif;max-width:640px'><h2 style='color:#C04365;margin:0 0 6px'>{escape(heading)}</h2>"
            + (f"<p style='color:#334155;margin:0 0 12px'>{escape(note)}</p>" if note else "")
            + f"<table style='border-collapse:collapse;width:100%;background:#fff;border:1px solid #E2E8F0'>{body}</table>"
            + f"<p style='margin:16px 0'><a href='{ticket_link(t['ticket_id'])}' style='background:#C04365;color:#fff;padding:10px 18px;border-radius:999px;text-decoration:none;font-weight:700'>Open the ticket</a></p>"
            + "<p style='color:#94A3B8;font-size:12px'>Nishka One Helpdesk</p></div>")


async def send_alert(t: dict, kind: str, ids: List[str], subject: str, heading: str, note: str = "", lead: str = "", ping: bool = True, wa_skip: tuple = ()) -> dict:
    """E-mail (+ WhatsApp + in-app when `ping`) to `ids`, recorded on the ticket (store_flow.emails) and in its activity."""
    ids = [i for i in dict.fromkeys(str(x) for x in ids) if i]
    people = [u async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "work_email": 1, "email": 1})]
    to = [{"employee_id": u["employee_id"], "name": u.get("name"), "email": (u.get("work_email") or u.get("email") or "").strip()} for u in people]
    emails = sorted({x["email"] for x in to if x["email"]})
    test = bool((t.get("store_flow") or {}).get("test"))
    if test:
        result = "skipped — QA ticket"
    elif not emails:
        result = "no e-mail address"
    else:
        try:
            from routes.email_service import send_email
            r = await send_email(emails, subject, _html(t, heading, note))
            result = "sent" if r.get("success") else "suppressed (preview)" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
        except Exception as e:  # noqa: BLE001
            result = f"failed: {e}"
    pings = []
    if ping and not test:
        from routes.ticket_escalation import _ping, _summary, ticket_link
        wa = f"{heading} · {_summary(t)} | {lead or note} | Open: {ticket_link(t['ticket_id'])}"
        for i in ids:
            pings.append(await _ping(i, f"{heading} · {t['ticket_id']}", lead or note, wa, "ticket_escalated" if kind.startswith("day") else "ticket_assigned", t["ticket_id"], whatsapp=i not in wa_skip))
    rec = {"kind": kind, "at": _now().isoformat(), "to": to, "result": result, "pings": pings}
    await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$push": {"store_flow.emails": rec}})
    via = "e-mail" + (" + WhatsApp + app" if pings else "")
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "emailed", "performed_by": "system", "performed_by_name": "Nishka One",
                                         "details": f"{kind.capitalize()} {via} to {', '.join(x['name'] or x['employee_id'] for x in to) or 'nobody'} — e-mail {result}", "created_at": _now()})
    return rec


async def on_arrival(ticket_id: str) -> Optional[dict]:
    """The ticket reached the department (director approved, or raised by him): start the clock, tell the department head."""
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0})
    if not t or t.get("store_flow") is None:
        return None
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"store_flow.dept_at": _now().isoformat()}})
    s = await get_settings()
    steps = t["store_flow"].get("steps") or []
    by = f"approved by {steps[-1].get('by_name') or steps[-1]['name']}" if steps else f"raised by store director {t.get('created_by_name')}"
    store = t.get("store_name") or t.get("store_id")
    subj = f"[Nishka One] {ticket_id} · {store} · {t.get('type_name')} — {by}"
    lead = f"'{t.get('title')}' from {store}, raised by {t.get('created_by_name')} — {by}."
    return await send_alert(t, "arrival", s["arrival_ids"].get(t.get("category")) or [], subj, f"New {t.get('routed_to_department') or 'helpdesk'} ticket from {store}",
                            lead=lead, wa_skip=(str(t.get("assigned_to") or ""),))


async def on_comment(ticket: dict, comment: str, by_id: str, by_name: str) -> Optional[dict]:
    sf = ticket.get("store_flow") or {}
    if not sf.get("dept_at") or ticket.get("status") not in OPEN:
        return None
    s = await get_settings()
    ids = [i for i in (s["arrival_ids"].get(ticket.get("category")) or []) if i != str(by_id)]
    if not ids:
        return None
    subj = f"[Nishka One] {ticket['ticket_id']} · new comment from {by_name}"
    return await send_alert(ticket, "comment", ids, subj, f"New comment on {ticket['ticket_id']}", f"{by_name}: {comment[:600]}", ping=False)


async def run_store_flow_escalations(force: bool = False, dry_run: bool = False) -> dict:
    """Hourly (escalation window): still open N days (Sundays skipped when set) after reaching the department → that step's
    people get e-mail + WhatsApp + in-app, once; the ticket is marked escalated (first step = Level 2, next = Level 3 …)."""
    from routes.ticket_escalation import engine_settings, tracker
    now = _now()
    eng = await engine_settings()
    if not force and not (int(eng["esc_start"]) <= (now + UAE).hour < int(eng["esc_end"])):
        return {"skipped": True, "sent": 0}
    cfg = await get_settings()
    rules, skip = sorted(cfg["escalation"], key=lambda r: int(r["after_days"])), cfg["skip_sundays"]
    sun = "Sundays not counted" if skip else "Sundays counted"
    out, sent = [], 0
    async for t in db.tickets.find({"store_flow.dept_at": {"$ne": None}, "status": {"$in": OPEN}}, {"_id": 0, "attachments": 0}):
        start = _dt(t["store_flow"]["dept_at"])
        days = work_days(start, now, skip)
        done = {e.get("kind") for e in t["store_flow"].get("emails") or []}
        for n, r in enumerate(rules):
            kind = f"day{int(r['after_days'])}"
            if days < int(r["after_days"]) or kind in done:
                continue
            ids = step_ids(r, t.get("category"))
            if dry_run:
                out.append({"ticket_id": t["ticket_id"], "kind": kind, "days": days, "ids": ids})
                continue
            names = await _names(ids)
            store = t.get("store_name") or t.get("store_id")
            holder = t.get("assigned_to_name") or t.get("routed_to_department") or "the department"
            lead = f"'{t.get('title')}' from {store} is still open {days} days after it reached {holder} ({_when(start)}; {sun})."
            subj = f"[Nishka One] ⚠ {t['ticket_id']} still open after {days} days · {store} · {t.get('type_name')}"
            rec = await send_alert(t, kind, ids, subj, f"⚠️ Escalated to you · still open after {days} days", lead, lead=lead)
            level = n + 2
            hop = {"level": level, "employee_id": ids[0] if ids else None, "employee_name": names, "escalated_at": now.isoformat(), "after_days": days,
                   "emergency": bool(t.get("emergency")), "reason": f"Open for {days} days ({sun}) — {names} informed", "notified": rec["pings"]}
            await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"status": "escalated", "escalation_level": max(level, int(t.get("escalation_level") or 1)), "escalated_at": now, "updated_at": now},
                                                                        "$push": {"escalation_history": hop}})
            await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "escalated", "old_value": t.get("status"), "new_value": "escalated",
                                                 "performed_by": "system", "performed_by_name": "Nishka One", "details": f"Level {level} — {names} informed. {hop['reason']}.", "created_at": now})
            try:
                await tracker(t, f"⚠️ {t['ticket_id']} escalated", f"Still open after {days} days — {names} has been informed.", "ticket_escalated_cc", whatsapp=False)
            except Exception as e:  # noqa: BLE001
                logger.warning("[store-flow] requester ping failed: %s", e)
            out.append({"ticket_id": t["ticket_id"], "kind": kind, "days": days, "level": level, "result": rec["result"]})
            sent += 1
    return {"sent": sent, "dry_run": dry_run, "results": out}
