"""pt.329 — JewelStep payment-mode correction tickets (ITH017).
Structured form · Store Head approves same-day corrections, a Director (cluster / zonal / operations head, else COO) approves
older ones or the Store Head's own · fixed owner (Mansoor) — nobody else can take it · "Corrected in JewelStep" closes it ·
Finance copied (late approvals + every completion) · weekly Excel register to Finance + Javeed."""
import io
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes.ticket_escalation import (LOG, SETTINGS_COL, UAE, OPEN_FOR_ESCALATION, _app_url, _ddmm, _dt, _gate, _now, _ping, _summary,
                                      board_access, engine_settings, ticket_link)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/payment-corrections", tags=["Tickets"])

PM_CODE = "ITH017"
REPEAT_COL = "pm_repeat_alerts"
PM_TYPE = {"code": PM_CODE, "name": "JewelStep payment-mode correction (wrong Cash / Card / Tabby…)", "priority": "high", "sla_hours": 6, "structured": "payment_mode"}
DEFAULT_MODES = ["Cash", "Card", "Tabby", "Tamara", "Bank transfer", "Cheque", "Old gold exchange", "Gift voucher / credit note", "Other"]
TIER_LABEL = {"same_day": "Same-day correction", "within_3": "1–3 days old", "late": "Late correction (over 3 days)"}
DIRECTOR_ROLES = ("director", "cluster_director", "zonal_director")


async def ensure_pm_type() -> None:
    """Idempotent: the payment-mode correction type lives under IT & Hardware."""
    cat = await db.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0, "types.code": 1})
    if cat and PM_CODE not in {t.get("code") for t in (cat.get("types") or [])}:
        await db.ticket_categories.update_one({"category_id": "it_hardware"}, {"$push": {"types": PM_TYPE}, "$set": {"updated_at": _now().isoformat()}})


class PaymentCorrectionIn(BaseModel):
    invoice_no: str
    invoice_date: str          # DD/MM/YYYY or YYYY-MM-DD
    amount: float
    wrong_mode: str
    correct_mode: str
    reason: Optional[str] = ""


def _parse_date(s: str) -> datetime:
    s = (s or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    raise HTTPException(status_code=400, detail="Invoice date must be DD/MM/YYYY")


async def pm_modes() -> list:
    s = await engine_settings()
    return [str(m) for m in (s.get("pm_modes") or DEFAULT_MODES)]


async def pm_owner() -> dict:
    """The fixed owner: engine `pm_owner_id`, else the person on the ITH017 line (pt.638), else IT routing Level 1."""
    s = await engine_settings()
    eid = str(s.get("pm_owner_id") or "")
    if not eid:
        from routes.ticket_type_route import own_person
        eid = await own_person("it_hardware", PM_CODE)
    if not eid:
        routing = await db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0}) or {}
        eid = str((routing.get("level_1") or {}).get("employee_id") or "")
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1}) if eid else None
    return {"employee_id": eid or None, "name": (u or {}).get("name") or ""}


def tier_for(invoice_date: datetime, now: datetime) -> tuple:
    today = (now + UAE).date()
    age = (today - invoice_date.date()).days
    if age < 0:
        raise HTTPException(status_code=400, detail="Invoice date cannot be in the future")
    return age, ("same_day" if age == 0 else "within_3" if age <= 3 else "late")


async def _active(eid: str) -> Optional[dict]:
    return await db.users.find_one({"employee_id": str(eid), "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1}) if eid else None


async def pm_approver(creator: dict, store_id: str, tier: str, age: int) -> tuple:
    """(approver {employee_id,name,role_label}, rule text). Same-day + not the Store Head → Store Head; else Director →
    Operations Head → COO. The raiser never approves their own correction."""
    cid = str(creator.get("employee_id") or "")
    branch = await db.branches.find_one({"branch_id": store_id}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
    mgr = str(branch.get("manager_id") or "")
    if tier == "same_day":
        u = await _active(mgr) if mgr and mgr != cid else None
        if u:
            return {"employee_id": u["employee_id"], "name": u["name"], "role_label": "Store Head"}, f"Same-day correction → Store Head ({u['name'].split()[0].title()}) approves"
        why = "Raised by the Store Head" if mgr == cid else "No Store Head on record"
    else:
        why = f"Late correction — invoice is {age} days old" if tier == "late" else f"Invoice is {age} day{'s' if age != 1 else ''} old"
    from helpers.org import get_department_head
    cands = [(str(branch.get("director_id") or ""), "Director")]
    try:
        ops = await get_department_head("OPERATIONS")
    except Exception:  # noqa: BLE001
        ops = None
    cands += [(str(ops or ""), "Operations Head"), ("007", "COO")]
    for eid, label in cands:
        u = await _active(eid) if eid and eid != cid else None
        if u:
            return {"employee_id": u["employee_id"], "name": u["name"], "role_label": label}, f"{why} → {label} ({u['name'].split()[0].title()}) approves" + (" · Finance copied" if tier != "same_day" else "")
    raise HTTPException(status_code=400, detail="No approver is available for this store — ask admin to set the Store Head / Director on Branch Management")


async def prepare(body: PaymentCorrectionIn, creator: dict, store_id: str) -> dict:
    """Validate the form and work out tier / approver / owner. Returned dict is stored as ticket.payment_correction."""
    modes = await pm_modes()
    wrong, correct = (body.wrong_mode or "").strip(), (body.correct_mode or "").strip()
    if wrong not in modes or correct not in modes:
        raise HTTPException(status_code=400, detail=f"Payment mode must be one of: {', '.join(modes)}")
    if wrong == correct:
        raise HTTPException(status_code=400, detail="The wrong and the correct payment mode cannot be the same")
    if not (body.invoice_no or "").strip():
        raise HTTPException(status_code=400, detail="Invoice / bill number is required")
    if not (body.amount and body.amount > 0):
        raise HTTPException(status_code=400, detail="Invoice amount must be greater than zero")
    now = _now()
    inv = _parse_date(body.invoice_date)
    age, tier = tier_for(inv, now)
    approver, rule = await pm_approver(creator, store_id, tier, age)
    owner = await pm_owner()
    if not owner.get("employee_id"):
        raise HTTPException(status_code=400, detail="No IT owner configured for payment-mode corrections (Ticket Routing → Level 1)")
    return {"invoice_no": body.invoice_no.strip()[:40], "invoice_date": inv.strftime("%Y-%m-%d"), "invoice_date_ddmm": inv.strftime("%d/%m/%Y"), "amount": round(float(body.amount), 2),
            "wrong_mode": wrong, "correct_mode": correct, "reason": (body.reason or "").strip()[:500], "age_days": age, "tier": tier, "tier_label": TIER_LABEL[tier], "late": tier == "late",
            "approver": approver, "approval_rule": rule, "owner": owner, "approved_at": None, "approved_by": None, "corrected": None, "finance_notified": []}


def pm_title(d: dict) -> str:
    return f"Payment-mode correction · Inv {d['invoice_no']} · {d['wrong_mode']} → {d['correct_mode']} · AED {d['amount']:,.2f}"


def pm_description(d: dict, creator_name: str) -> str:
    return "\n".join([f"JewelStep payment-mode correction requested by {creator_name}.",
                      f"Invoice / bill: {d['invoice_no']} dated {d['invoice_date_ddmm']} · AED {d['amount']:,.2f}",
                      f"Recorded as: {d['wrong_mode']} → should be: {d['correct_mode']}",
                      f"Reason: {d['reason'] or '—'}",
                      f"{d['tier_label']} · {d['approval_rule']}",
                      f"Only {d['owner']['name'] or 'the IT owner'} corrects it in JewelStep; the store confirms afterwards."])


async def finance_ids() -> list:
    s = await engine_settings()
    return [str(x) for x in (s.get("pm_finance_ids") or ["107"]) if str(x)]


async def notify_finance(ticket: dict, event: str, by_name: str = "") -> list:
    d = ticket.get("payment_correction") or {}
    tid = ticket["ticket_id"]
    head = {"raised_late": f"⚠️ Late payment-mode correction raised · {tid}", "approved": f"✅ Payment-mode correction approved · {tid}", "corrected": f"💳 Payment-mode corrected in JewelStep · {tid}"}[event]
    lead = (f"Inv {d.get('invoice_no')} ({d.get('invoice_date_ddmm')}) · AED {d.get('amount', 0):,.2f} · {d.get('wrong_mode')} → {d.get('correct_mode')} · {ticket.get('store_name') or ticket.get('store_id')}"
            + (f" · {d.get('tier_label')}" if d.get("tier") != "same_day" else "") + (f" · by {by_name}" if by_name else ""))
    wa = f"{head} | {lead} | Raised by {ticket.get('created_by_name')} · {_summary(ticket)} | Open: {ticket_link(tid)}"
    rows = [await _ping(eid, head, lead, wa, f"pm_{event}", tid) for eid in await finance_ids() if eid != str(ticket.get("created_by") or "")]
    if rows:
        await db.tickets.update_one({"ticket_id": tid}, {"$push": {"payment_correction.finance_notified": {"event": event, "at": _now().isoformat(), "to": [r["employee_id"] for r in rows]}}})
    return rows


def is_pm(ticket: Optional[dict]) -> bool:
    return bool(ticket) and (ticket.get("type_code") == PM_CODE or bool(ticket.get("payment_correction")))


async def can_approve(ticket: dict, actor_id: str) -> bool:
    from helpers.session_auth import actor_rank
    if str(ticket.get("pending_approval_by") or "") == str(actor_id):
        return True
    u = await db.users.find_one({"employee_id": str(actor_id)}, {"_id": 0}) or {}
    return actor_rank(u) >= 1000 or str(actor_id) == "007"


# ───────────────────────── endpoints ─────────────────────────
class PreviewIn(BaseModel):
    store_id: str
    invoice_date: str


@router.get("/options")
async def options(request: Request):
    from helpers.session_auth import current_actor
    if not current_actor(request):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    s = await engine_settings()
    return {"modes": await pm_modes(), "owner": await pm_owner(), "finance_ids": await finance_ids(), "type_code": PM_CODE,
            "rules": ["Same-day correction → the Store Head approves (a Director when the Store Head raised it).",
                      "Invoice 1–3 days old → a Director approves; Finance is copied.",
                      "Over 3 days → flagged as a late correction; Director approves, Finance copied at once.",
                      f"Only {(await pm_owner()).get('name') or 'the IT owner'} corrects it in JewelStep — the ticket cannot be reassigned.",
                      repeat_rule(s)["rule"] + ".",
                      f"Weekly register (Excel) every {['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][int(s.get('pm_register_day', 0))]} {int(s.get('pm_register_hour_uae', 9)):02d}:00 UAE → {', '.join(s.get('pm_register_ids') or ['107', '007'])}"]}


@router.post("/preview")
async def preview(body: PreviewIn, request: Request):
    """Who will approve for this store + invoice date (shown live on the form)."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    inv = _parse_date(body.invoice_date)
    age, tier = tier_for(inv, _now())
    approver, rule = await pm_approver(actor, body.store_id, tier, age)
    return {"age_days": age, "tier": tier, "tier_label": TIER_LABEL[tier], "late": tier == "late", "approver": approver, "approval_rule": rule, "owner": await pm_owner()}


class CompleteIn(BaseModel):
    note: Optional[str] = ""
    before_photo: Optional[str] = ""   # pt.594 — BEFORE / AFTER screenshots are required
    after_photo: Optional[str] = ""


class AgainIn(BaseModel):
    note: str = ""


async def _owner_on_open(ticket_id: str, request: Request) -> tuple:
    """(ticket, actor id, actor name) — the fixed owner (or an admin) on a payment-mode correction that is open for work."""
    from helpers.session_auth import current_actor, actor_rank
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not t or not is_pm(t):
        raise HTTPException(status_code=404, detail="Payment-mode correction ticket not found")
    eid = str(actor.get("employee_id") or "")
    if eid != str(t.get("assigned_to") or "") and actor_rank(actor) < 1000:
        raise HTTPException(status_code=403, detail=f"Only {t.get('assigned_to_name') or 'the owner'} can record the correction")
    if t.get("status") not in OPEN_FOR_ESCALATION:
        raise HTTPException(status_code=400, detail="This ticket is not open for correction")
    return t, eid, actor.get("name") or eid


async def park_sent_back(t: dict) -> list:
    """pt.650 — a ticket reopened before the reopen itself cleared 'corrected' (older tickets): that try moves to the list of tries
    with who sent it back, so the owner can answer again. Returns every try so far."""
    d = t.get("payment_correction") or {}
    tries = list(d.get("attempts") or [])
    old = d.get("corrected")
    if old:
        last = ((t.get("reopen_history") or [{}])[-1]) if t.get("reopened_at") else {}
        back = {"by": last.get("by") or t.get("resolution_rejected_by") or "", "by_name": last.get("by_name") or t.get("reopened_by_name") or "the store",
                "at": last.get("at") or _now().isoformat(), "reason": (last.get("reason") or t.get("resolution_rejection_reason") or "")[:300]}
        tries.append({**old, "not_fixed": back})
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"payment_correction.corrected": None}, "$push": {"payment_correction.attempts": tries[-1]}})
    return tries


@router.post("/{ticket_id}/complete")
async def complete(ticket_id: str, body: CompleteIn, request: Request):
    """The owner records 'Corrected in JewelStep' → ticket goes to the store for confirmation; Finance + store head told."""
    from routes.tickets import resolve_ticket
    t, eid, _name = await _owner_on_open(ticket_id, request)
    actor = {"name": _name}
    from routes.tickets import fix_photos_for
    fix_photos_for(t, body.before_photo, body.after_photo)   # checked before anything is written
    await park_sent_back(t)
    d = t.get("payment_correction") or {}
    now = _now()
    note = (body.note or "").strip()[:500]
    corrected = {"by": eid, "by_name": actor.get("name") or eid, "at": now.isoformat(), "at_ddmm": _ddmm(now), "note": note}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"payment_correction.corrected": corrected, "updated_at": now}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "payment_corrected", "performed_by": eid, "performed_by_name": actor.get("name") or eid,
                                         "details": f"Corrected in JewelStep: Inv {d.get('invoice_no')} · {d.get('wrong_mode')} → {d.get('correct_mode')} · AED {d.get('amount', 0):,.2f}" + (f" · {note}" if note else ""), "created_at": now})
    res = await resolve_ticket(ticket_id, resolved_by=eid, resolution_notes=f"Corrected in JewelStep: {d.get('wrong_mode')} → {d.get('correct_mode')} on Inv {d.get('invoice_no')} ({_ddmm(now)})" + (f". {note}" if note else ""), root_cause="payment_mode_correction", before_photo=body.before_photo, after_photo=body.after_photo)
    fresh = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    told = await notify_finance(fresh, "corrected", by_name=actor.get("name") or eid)
    # requester + store head: WhatsApp + in-app (the requester also gets the standard confirmation notification)
    lead = f"Inv {d.get('invoice_no')} is now recorded as {d.get('correct_mode')} (was {d.get('wrong_mode')}). Please confirm on the ticket."
    wa = f"💳 Payment mode corrected · {_summary(fresh)} | {lead} | Confirm: {ticket_link(ticket_id)}"
    for who in {str(fresh.get("created_by") or ""), str((d.get("approver") or {}).get("employee_id") or "")}:
        if who:
            told.append(await _ping(who, f"Payment mode corrected · {ticket_id}", lead, wa, "pm_corrected_store", ticket_id))
    return {"success": True, "message": res.get("message"), "corrected": corrected, "notified": told}


@router.post("/{ticket_id}/confirm-again")
async def confirm_again(ticket_id: str, body: AgainIn, request: Request):
    """pt.650 — the store sent a correction back but nothing needs changing: the owner says why and the store is asked to confirm again
    (no new screenshots — the ones of the correction stay on the ticket)."""
    from routes.tickets import finish_ticket
    t, eid, name = await _owner_on_open(ticket_id, request)
    note = (body.note or "").strip()[:500]
    if len(note) < 5:
        raise HTTPException(status_code=400, detail="Tell the store why it is already correct — a short note is needed")
    tries = await park_sent_back(t)
    if not tries:
        raise HTTPException(status_code=400, detail="This is for a correction the store sent back — record the correction first with “Corrected in JewelStep”")
    d = t.get("payment_correction") or {}
    now = _now()
    corrected = {"by": eid, "by_name": name, "at": now.isoformat(), "at_ddmm": _ddmm(now), "note": note, "already_correct": True, "first_at": tries[-1].get("at")}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"payment_correction.corrected": corrected, "updated_at": now}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "payment_confirm_again", "performed_by": eid, "performed_by_name": name,
                                         "details": f"Checked again — already correct in JewelStep: Inv {d.get('invoice_no')} · {d.get('wrong_mode')} → {d.get('correct_mode')} · {note}", "created_at": now})
    res = await finish_ticket({**t, "payment_correction": {**d, "corrected": corrected}}, eid, f"Checked again — already correct in JewelStep: {d.get('wrong_mode')} → {d.get('correct_mode')} on Inv {d.get('invoice_no')}. {note}",
                              "payment_mode_correction", t.get("fix_photos"))
    fresh = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    lead = f"{name} checked Inv {d.get('invoice_no')} again: it is recorded as {d.get('correct_mode')} (was {d.get('wrong_mode')}). {note} Please confirm on the ticket."
    wa = f"💳 Checked again — already correct · {_summary(fresh)} | {lead} | Confirm: {ticket_link(ticket_id)}"
    told = [await _ping(who, f"Please confirm again · {ticket_id}", lead, wa, "pm_corrected_store", ticket_id)
            for who in {str(fresh.get("created_by") or ""), str((d.get("approver") or {}).get("employee_id") or "")} if who]
    return {"success": True, "message": res.get("message"), "corrected": corrected, "notified": told}


def _row(t: dict) -> dict:
    d = t.get("payment_correction") or {}
    c = d.get("corrected") or {}
    return {"ticket_id": t["ticket_id"], "store_id": t.get("store_id"), "store": t.get("store_name") or t.get("store_id"), "raised_at": _dt(t.get("created_at")).isoformat() if _dt(t.get("created_at")) else None,
            "raised_ddmm": _ddmm(_dt(t.get("created_at"))) if _dt(t.get("created_at")) else "", "raised_by": t.get("created_by_name"), "raised_by_id": str(t.get("created_by") or ""), "invoice_no": d.get("invoice_no"), "invoice_date_ddmm": d.get("invoice_date_ddmm"),
            "amount": d.get("amount"), "wrong_mode": d.get("wrong_mode"), "correct_mode": d.get("correct_mode"), "reason": d.get("reason"), "age_days": d.get("age_days"), "tier": d.get("tier"), "tier_label": d.get("tier_label"),
            "approver": (d.get("approver") or {}).get("name"), "approver_role": (d.get("approver") or {}).get("role_label"), "approved_at": t.get("approved_at").isoformat() if isinstance(t.get("approved_at"), datetime) else t.get("approved_at"),
            "approved_ddmm": _ddmm(_dt(t.get("approved_at"))) if _dt(t.get("approved_at")) else "", "owner": t.get("assigned_to_name"), "corrected_at": c.get("at"), "corrected_ddmm": c.get("at_ddmm") or "", "corrected_note": c.get("note"),
            "status": t.get("status"), "confirmed_ddmm": _ddmm(_dt(t.get("store_confirmed_at"))) if _dt(t.get("store_confirmed_at")) else "", "confirm_mode": t.get("confirm_mode"),
            "repeat_alert": (d.get("repeat_alert") or {}).get("count") or None,
            "coaching_note": _note_text((d.get("repeat_alert") or {}).get("coaching")), "finance_review": _note_text((d.get("repeat_alert") or {}).get("review"))}


def _note_text(e: Optional[dict]) -> str:
    """'by NAME on DD/MM/YYYY — note' for the Excel register."""
    if not e:
        return ""
    return f"{e.get('by_name') or e.get('by')} · {e.get('at_ddmm')}" + (f" — {e['note']}" if e.get("note") else "")


async def register_rows(start: datetime, end: datetime, store: Optional[str] = None, cashier: Optional[str] = None) -> list:
    q = {"type_code": PM_CODE, "$or": [{"created_at": {"$gte": start, "$lt": end}}, {"payment_correction.corrected.at": {"$gte": start.isoformat(), "$lt": end.isoformat()}}]}
    if store:
        q["store_id"] = store.upper()
    if cashier:
        q["created_by"] = str(cashier)
    rows = [_row(t) async for t in db.tickets.find(q, {"_id": 0, "attachments": 0, "description": 0, "comments": 0}).sort("created_at", -1)]
    return rows


# ───────────────────────── pt.330 — repeat-offender alert (same cashier) ─────────────────────────
def repeat_rule(s: dict) -> dict:
    thr, win = int(s.get("pm_repeat_threshold") or 3), int(s.get("pm_repeat_window_days") or 30)
    return {"threshold": thr, "window_days": win, "rule": f"{thr}+ payment-mode corrections by the same cashier within {win} days → Store Head (Director when the cashier is the Store Head) + Finance told once per window"}


async def cashier_counts(since: datetime, cashier: Optional[str] = None) -> dict:
    """{cashier_id: {cashier_id, cashier, store_id, store, count, amount, late, tickets[], last_at}} for corrections raised since `since` (rejected / cancelled ignored)."""
    q = {"type_code": PM_CODE, "created_at": {"$gte": since}, "status": {"$nin": ["rejected", "cancelled"]}}
    if cashier:  # pt.516 — the cashier is the staff member picked on the ticket (older tickets: the person who raised it)
        q["$or"] = [{"for_employee.employee_id": str(cashier)}, {"for_employee.employee_id": {"$in": [None, ""]}, "created_by": str(cashier)}]
    out: dict = {}
    async for t in db.tickets.find(q, {"_id": 0, "ticket_id": 1, "created_by": 1, "created_by_name": 1, "for_employee": 1, "store_id": 1, "store_name": 1, "created_at": 1, "payment_correction.amount": 1, "payment_correction.tier": 1}).sort("created_at", 1):
        fe = t.get("for_employee") or {}
        cid = str(fe.get("employee_id") or t.get("created_by") or "")
        d = out.setdefault(cid, {"cashier_id": cid, "cashier": (fe.get("name") if fe.get("employee_id") else None) or t.get("created_by_name") or cid, "store_id": str(t.get("store_id") or "").upper(), "store": t.get("store_name") or t.get("store_id"), "count": 0, "amount": 0.0, "late": 0, "tickets": [], "last_at": None, "last_ddmm": ""})
        pc = t.get("payment_correction") or {}
        d["count"] += 1
        d["amount"] = round(d["amount"] + float(pc.get("amount") or 0), 2)
        d["late"] += 1 if pc.get("tier") == "late" else 0
        d["tickets"].append(t["ticket_id"])
        d["last_at"], d["last_ddmm"] = _dt(t["created_at"]).isoformat(), _ddmm(t["created_at"])
    return out


async def check_repeat_offender(ticket: dict) -> Optional[dict]:
    """After a correction is raised: ≥ threshold by the same cashier inside the window → Store Head (Director when the cashier IS the
    Store Head) + Finance, WhatsApp + in-app, once per cashier per window."""
    s = await engine_settings()
    rule = repeat_rule(s)
    cid, tid = str((ticket.get("for_employee") or {}).get("employee_id") or ticket.get("created_by") or ""), ticket["ticket_id"]
    now = _now()
    since = now - timedelta(days=rule["window_days"])
    c = (await cashier_counts(since, cid)).get(cid)
    if not c or c["count"] < rule["threshold"]:
        return None
    if await db[REPEAT_COL].find_one({"cashier_id": cid, "sent_at": {"$gte": since}}, {"_id": 1}):
        return None
    store = str(ticket.get("store_id") or "").upper()
    branch = await db.branches.find_one({"branch_id": store}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
    head = str(branch.get("manager_id") or "")
    if not head or head == cid:
        head = str(branch.get("director_id") or "")
    people = [p for p in dict.fromkeys([head, *await finance_ids()]) if p and p != cid]
    lead = (f"{c['cashier']} ({ticket.get('store_name') or store}) has raised {c['count']} payment-mode corrections in the last {rule['window_days']} days — AED {c['amount']:,.2f}"
            + (f", {c['late']} late" if c["late"] else "") + f". Latest: {tid}. Please check the billing practice at the counter.")
    wa = f"🔁 Repeat payment-mode corrections · {c['cashier']} · {store} | {lead} | Register: {_app_url()}/tickets/pm-register"
    rows = [await _ping(eid, f"🔁 Repeat corrections · {c['cashier']}", lead, wa, "pm_repeat_offender", tid) for eid in people]
    doc = {"alert_id": str(uuid.uuid4()), "cashier_id": cid, "cashier": c["cashier"], "store_id": store, "store": ticket.get("store_name") or store, "count": c["count"], "amount": c["amount"], "late": c["late"],
           "threshold": rule["threshold"], "window_days": rule["window_days"], "tickets": c["tickets"], "trigger_ticket": tid, "sent_at": now, "notified": rows}
    await db[REPEAT_COL].insert_one(dict(doc))
    doc.pop("_id", None)
    await db.tickets.update_one({"ticket_id": tid}, {"$set": {"payment_correction.repeat_alert": {"count": c["count"], "at": now.isoformat(), "to": [r["name"] or r["employee_id"] for r in rows]}}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "repeat_offender_alert", "performed_by": "system", "performed_by_name": "Nishka One",
                                         "details": f"Repeat corrections: {c['count']} by {c['cashier']} in {rule['window_days']} days — {', '.join(r['name'] or r['employee_id'] for r in rows) or 'nobody'} told", "created_at": now})
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "pm_repeat", "ticket_id": tid, "store": store, "cashier_id": cid, "count": c["count"], "at": now.isoformat(), "by": "system", "notified": rows, "summary": lead})
    doc["sent_at"] = now.isoformat()
    return doc


async def repeat_summary(now: datetime, actor: Optional[dict] = None) -> dict:
    """Live counts per cashier in the current window: offenders (≥ threshold, with the alert they got) + watch list (one away).
    pt.332 — each offender row carries the alert's coaching note / Finance review and what THIS viewer may do."""
    s = await engine_settings()
    rule = repeat_rule(s)
    since = now - timedelta(days=rule["window_days"])
    counts = await cashier_counts(since)
    alerts: dict = {}
    async for a in db[REPEAT_COL].find({"sent_at": {"$gte": since}}, {"_id": 0}).sort("sent_at", -1):
        alerts.setdefault(a["cashier_id"], a)
    review_ok = await can_review(actor) if actor else False

    async def fin(c):
        a = alerts.get(c["cashier_id"])
        return {**c, "alerted_at": a["sent_at"].isoformat() if a and isinstance(a.get("sent_at"), datetime) else (a or {}).get("sent_at"), "alerted_ddmm": _ddmm((a or {}).get("sent_at")) if a else "",
                "alerted_to": [n.get("name") or n.get("employee_id") for n in (a or {}).get("notified") or []],
                **(alert_state(a, (await can_coach(a, actor)) if actor else False, review_ok) if a else {"alert_id": None, "coaching": None, "review": None, "can_coach": False, "can_review": False})}
    offenders = sorted([await fin(c) for c in counts.values() if c["count"] >= rule["threshold"]], key=lambda x: (-x["count"], x["cashier"]))
    watch = sorted([await fin(c) for c in counts.values() if c["count"] == rule["threshold"] - 1], key=lambda x: x["cashier"])
    return {**rule, "since_ddmm": (since + UAE).strftime("%d/%m/%Y"), "offenders": offenders, "watch": watch,
            "coaching_rule": "The Store Head records a short coaching note on the alert (what was discussed with the cashier) — Finance is told and marks it Reviewed."}


@router.get("/repeat-offenders")
async def repeat_offenders(request: Request):
    actor = await _register_access(request)
    return await repeat_summary(_now(), actor)


# ───────────────────────── pt.332 — coaching note (Store Head) · Finance review ─────────────────────────
class NoteIn(BaseModel):
    note: Optional[str] = ""


def _entry(actor: dict, note: str, now: datetime) -> dict:
    return {"by": str(actor.get("employee_id") or ""), "by_name": actor.get("name") or "", "at": now.isoformat(), "at_ddmm": _ddmm(now), "note": (note or "").strip()}


def alert_state(a: dict, coach_ok: bool, review_ok: bool) -> dict:
    return {"alert_id": a.get("alert_id"), "coaching": a.get("coaching"), "review": a.get("review"), "coaching_history": a.get("coaching_history") or [],
            "can_coach": bool(coach_ok), "can_review": bool(review_ok)}


async def can_coach(a: dict, actor: Optional[dict]) -> bool:
    """Store Head group for the alert's store: branch manager / director, directors covering the branch, whoever the alert was sent
    to (minus Finance), admins. Never the cashier."""
    from helpers.session_auth import actor_rank
    eid = str((actor or {}).get("employee_id") or "")
    if not eid or eid == str(a.get("cashier_id") or ""):
        return False
    if actor_rank(actor) >= 1000 or eid == "007":
        return True
    store = str(a.get("store_id") or "").upper()
    branch = await db.branches.find_one({"branch_id": store}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
    if eid in {str(branch.get("manager_id") or ""), str(branch.get("director_id") or "")}:
        return True
    fin = set(await finance_ids())
    if eid in {str(n.get("employee_id")) for n in (a.get("notified") or [])} - fin:
        return True
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "role": 1, "branch_id": 1, "assigned_branches": 1}) or {}
    return (u.get("role") or "").lower() in DIRECTOR_ROLES and store in {str(b).upper() for b in [u.get("branch_id"), *(u.get("assigned_branches") or [])] if b}


async def can_review(actor: Optional[dict]) -> bool:
    from helpers.session_auth import actor_rank
    eid = str((actor or {}).get("employee_id") or "")
    return bool(eid) and (eid in await finance_ids() or actor_rank(actor) >= 1000 or eid == "007")


async def _alert_or_404(alert_id: str) -> dict:
    a = await db[REPEAT_COL].find_one({"alert_id": alert_id}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Repeat-offender alert not found")
    return a


async def _actor(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return actor


@router.post("/repeat-offenders/{alert_id}/coaching")
async def coaching_note(alert_id: str, body: NoteIn, request: Request):
    """Store Head records what was discussed with the cashier. Finance + everyone the alert went to are told; logged on the trigger ticket."""
    actor = await _actor(request)
    a = await _alert_or_404(alert_id)
    if not await can_coach(a, actor):
        raise HTTPException(status_code=403, detail="Only the Store Head / a director of that store (or admin) can record the coaching note")
    if len((body.note or "").strip()) < 5:
        raise HTTPException(status_code=400, detail="Please write a short note (at least 5 characters) — what was discussed and agreed with the cashier")
    now = _now()
    e = _entry(actor, body.note, now)
    await db[REPEAT_COL].update_one({"alert_id": alert_id}, {"$set": {"coaching": e}, "$push": {"coaching_history": e}})
    tid = a.get("trigger_ticket")
    await db.tickets.update_one({"ticket_id": tid}, {"$set": {"payment_correction.repeat_alert.coaching": e}})
    people = [p for p in dict.fromkeys([*await finance_ids(), *[str(n.get("employee_id")) for n in (a.get("notified") or [])]]) if p and p != e["by"] and p != str(a.get("cashier_id") or "")]
    lead = f"{e['by_name']} coached {a.get('cashier')} ({a.get('store')}) after {a.get('count')} payment-mode corrections: “{e['note']}”"
    wa = f"🗒 Coaching note · {a.get('cashier')} · {a.get('store_id')} | {lead} | Register: {_app_url()}/tickets/pm-register"
    rows = [await _ping(eid, f"🗒 Coaching note · {a.get('cashier')}", lead, wa, "pm_coaching_note", tid) for eid in people]
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "coaching_note", "performed_by": e["by"], "performed_by_name": e["by_name"],
                                         "details": f"Coaching note on the repeat-corrections alert: {e['note']}", "created_at": now})
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "pm_coaching", "ticket_id": tid, "alert_id": alert_id, "cashier_id": a.get("cashier_id"), "at": now.isoformat(), "by": e["by"], "notified": rows, "summary": lead})
    return {"success": True, "coaching": e, "notified": rows}


@router.post("/repeat-offenders/{alert_id}/review")
async def finance_review(alert_id: str, body: NoteIn, request: Request):
    """Finance closes the loop: 'Reviewed' (optional reply). The Store Head who coached + the alert's recipients are told."""
    actor = await _actor(request)
    a = await _alert_or_404(alert_id)
    if not await can_review(actor):
        raise HTTPException(status_code=403, detail="Only Finance (or admin) can mark a repeat-offender alert as reviewed")
    now = _now()
    e = _entry(actor, body.note, now)
    await db[REPEAT_COL].update_one({"alert_id": alert_id}, {"$set": {"review": e}})
    tid = a.get("trigger_ticket")
    await db.tickets.update_one({"ticket_id": tid}, {"$set": {"payment_correction.repeat_alert.review": e}})
    coach = str((a.get("coaching") or {}).get("by") or "")
    fin = set(await finance_ids())
    people = [p for p in dict.fromkeys([coach, *[str(n.get("employee_id")) for n in (a.get("notified") or [])]]) if p and p != e["by"] and p not in fin and p != str(a.get("cashier_id") or "")]
    lead = f"Finance ({e['by_name']}) reviewed the repeat-corrections alert for {a.get('cashier')} ({a.get('store')})" + (f": “{e['note']}”" if e["note"] else ".")
    wa = f"✅ Reviewed by Finance · {a.get('cashier')} · {a.get('store_id')} | {lead} | Register: {_app_url()}/tickets/pm-register"
    rows = [await _ping(eid, f"✅ Reviewed by Finance · {a.get('cashier')}", lead, wa, "pm_coaching_reviewed", tid) for eid in people]
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "coaching_reviewed", "performed_by": e["by"], "performed_by_name": e["by_name"],
                                         "details": "Finance reviewed the repeat-corrections alert" + (f": {e['note']}" if e["note"] else ""), "created_at": now})
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "pm_review", "ticket_id": tid, "alert_id": alert_id, "cashier_id": a.get("cashier_id"), "at": now.isoformat(), "by": e["by"], "notified": rows, "summary": lead})
    return {"success": True, "review": e, "notified": rows}


async def ticket_repeat_state(ticket: dict, actor: Optional[dict]) -> Optional[dict]:
    """Attached as ticket.repeat on GET /tickets/{id} for the trigger ticket of a repeat-offender alert."""
    if not ((ticket.get("payment_correction") or {}).get("repeat_alert")):
        return None
    a = await db[REPEAT_COL].find_one({"trigger_ticket": ticket["ticket_id"]}, {"_id": 0})
    if not a:
        return None
    return {**alert_state(a, await can_coach(a, actor), await can_review(actor)), "cashier": a.get("cashier"), "cashier_id": a.get("cashier_id"), "store": a.get("store"), "count": a.get("count"),
            "window_days": a.get("window_days"), "sent_ddmm": _ddmm(a.get("sent_at")), "told": [n.get("name") or n.get("employee_id") for n in (a.get("notified") or [])]}


async def _register_access(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    eid = str(actor.get("employee_id") or "")
    if await board_access(actor) or eid in await finance_ids() or eid == (await pm_owner()).get("employee_id"):
        return actor
    raise HTTPException(status_code=403, detail="The payment-corrections register is for Finance, IT and management")


def _window(days: Optional[int], frm: Optional[str], to: Optional[str], now: datetime, month: Optional[str] = None) -> tuple:
    if month:
        if len(month) != 7 or month[4] != "-" or not month[:4].isdigit() or not month[5:].isdigit() or not 1 <= int(month[5:]) <= 12:
            raise HTTPException(status_code=400, detail="month must look like 2026-05")
        from routes.ticket_jobs import month_window
        s, e, _, _ = month_window(month, now)
        return s, e
    if frm or to:
        s = _parse_date(frm) if frm else (now + UAE - timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        e = (_parse_date(to) + timedelta(days=1)) if to else (now + UAE + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        return s.replace(tzinfo=timezone.utc) - UAE, e.replace(tzinfo=timezone.utc) - UAE
    d = int(days or 30)
    start = (now + UAE - timedelta(days=d)).replace(hour=0, minute=0, second=0, microsecond=0) - UAE
    return start, now + timedelta(days=1)


def _label(start: datetime, end: datetime, month: Optional[str]) -> str:
    if month:
        return (start + UAE).strftime("%B %Y")
    return f"{(start + UAE).strftime('%d/%m/%Y')} – {(end + UAE - timedelta(seconds=1)).strftime('%d/%m/%Y')}"


@router.get("")
async def register(request: Request, days: Optional[int] = 30, frm: Optional[str] = None, to: Optional[str] = None, store: Optional[str] = None, month: Optional[str] = None, cashier: Optional[str] = None):
    """Finance / IT / management register. Filters: month=YYYY-MM (else frm/to or last `days`), store, cashier (employee id)."""
    actor = await _register_access(request)
    now = _now()
    month = (month or "").strip() or None
    cashier = (cashier or "").strip() or None
    start, end = _window(days, frm, to, now, month)
    rows_all = await register_rows(start, end, store)
    rows = [r for r in rows_all if not cashier or r["raised_by_id"] == cashier]
    cashiers: dict = {}
    for r in rows_all:
        c = cashiers.setdefault(r["raised_by_id"], {"employee_id": r["raised_by_id"], "name": r["raised_by"] or r["raised_by_id"], "count": 0})
        c["count"] += 1
    stores = sorted({str(x).upper() for x in await db.tickets.distinct("store_id", {"type_code": PM_CODE, "created_at": {"$gte": start, "$lt": end}}) if x})
    s = await engine_settings()
    return {"from": (start + UAE).strftime("%d/%m/%Y"), "to": (end + UAE - timedelta(seconds=1)).strftime("%d/%m/%Y"), "label": _label(start, end, month), "month": (start + UAE).strftime("%Y-%m") if month else None,
            "filters": {"month": month, "store": (store or "").upper() or None, "cashier": cashier}, "rows": rows, "total": len(rows),
            "late": sum(1 for r in rows if r["tier"] == "late"), "open": sum(1 for r in rows if r["status"] in OPEN_FOR_ESCALATION or r["status"] == "pending_approval"),
            "corrected": sum(1 for r in rows if r["corrected_at"]), "amount": round(sum(float(r["amount"] or 0) for r in rows), 2),
            "cashiers": sorted(cashiers.values(), key=lambda c: (-c["count"], c["name"])), "stores": stores, "repeat": await repeat_summary(now, actor),
            "register_rule": f"Weekly Excel register every {['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][int(s.get('pm_register_day', 0))]} {int(s.get('pm_register_hour_uae', 9)):02d}:00 UAE → {', '.join(s.get('pm_register_ids') or ['107', '007'])}" + ("" if s.get("pm_register_enabled", True) else " (disabled)"),
            "last_sent": s.get("pm_register_last")}


def register_excel(rows: list, label: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Corrections"
    ws.append([f"JewelStep payment-mode corrections · {label}"])
    ws["A1"].font = Font(bold=True, size=12)
    heads = ["Ticket", "Store", "Raised (UAE)", "Raised by", "Cashier id", "Invoice no", "Invoice date", "Amount (AED)", "Recorded as", "Corrected to", "Reason", "Invoice age (days)", "Tier", "Approver", "Role", "Approved (UAE)", "IT owner", "Corrected (UAE)", "Correction note", "Status", "Store confirmed (UAE)", "Repeat alert (count)", "Coaching note", "Finance review"]
    keys = ["ticket_id", "store", "raised_ddmm", "raised_by", "raised_by_id", "invoice_no", "invoice_date_ddmm", "amount", "wrong_mode", "correct_mode", "reason", "age_days", "tier_label", "approver", "approver_role", "approved_ddmm", "owner", "corrected_ddmm", "corrected_note", "status", "confirmed_ddmm", "repeat_alert", "coaching_note", "finance_review"]
    ws.append(heads)
    for c in ws[2]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="7F1D1D")
    for r in rows:
        ws.append([r.get(k) if r.get(k) is not None else "" for k in keys])
    for i, k in enumerate(heads, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, min(40, max([len(str(k))] + [len(str(r.get(keys[i - 1]) or "")) for r in rows]) + 2))
    ws.freeze_panes = "A3"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.get("/excel")
async def register_download(request: Request, days: Optional[int] = 30, frm: Optional[str] = None, to: Optional[str] = None, store: Optional[str] = None, month: Optional[str] = None, cashier: Optional[str] = None):
    from fastapi.responses import Response
    await _register_access(request)
    now = _now()
    month = (month or "").strip() or None
    start, end = _window(days, frm, to, now, month)
    rows = await register_rows(start, end, store, (cashier or "").strip() or None)
    label = _label(start, end, month) + (f" · {store.upper()}" if store else "") + (f" · cashier {(cashier or '').strip()}" if (cashier or "").strip() else "")
    fname = f"payment-mode-corrections-{(start + UAE).strftime('%Y%m%d')}-{(end + UAE - timedelta(seconds=1)).strftime('%Y%m%d')}" + (f"-{store.upper()}" if store else "") + ".xlsx"
    return Response(content=register_excel(rows, label), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


# ───────────────────────── weekly register job ─────────────────────────
async def run_pm_register(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """On pm_register_day at pm_register_hour_uae (once a week): previous Mon–Sun corrections → Excel e-mail + in-app summary to pm_register_ids."""
    now = _now()
    s = await engine_settings()
    uae = now + UAE
    if not force:
        if not s.get("pm_register_enabled", True):
            return {"skipped": True, "reason": "register disabled"}
        if uae.weekday() != int(s.get("pm_register_day", 0)) or uae.hour != int(s.get("pm_register_hour_uae", 9)):
            return {"skipped": True, "reason": "not the register day/hour"}
        if s.get("pm_register_last") == uae.strftime("%Y-%m-%d"):
            return {"skipped": True, "reason": "already sent today"}
    end_local = uae.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=uae.weekday())  # this Monday 00:00 UAE
    start_local = end_local - timedelta(days=7)
    start, end = start_local - UAE, end_local - UAE
    rows = await register_rows(start, end)
    label = f"{start_local.strftime('%d/%m/%Y')} – {(end_local - timedelta(days=1)).strftime('%d/%m/%Y')}"
    ids = [str(x) for x in (s.get("pm_register_ids") or ["107", "007"]) if str(x)]
    summary = (f"{len(rows)} payment-mode correction{'s' if len(rows) != 1 else ''} · AED {sum(float(r['amount'] or 0) for r in rows):,.2f} · {sum(1 for r in rows if r['tier'] == 'late')} late · "
               f"{sum(1 for r in rows if r['corrected_at'])} corrected · {sum(1 for r in rows if r['status'] in OPEN_FOR_ESCALATION or r['status'] == 'pending_approval')} still open")
    if dry_run:
        return {"dry_run": True, "period": label, "rows": rows, "to": ids, "summary": summary}
    from routes.email_service import send_email_with_attachments
    from routes.procurement_alerts import _contacts
    people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
    emails = sorted({p["email"] for p in people if p.get("email")})
    email = {"success": False, "reason": "no e-mail addresses", "to": emails}
    if emails:
        fname = f"payment-mode-corrections-{start_local.strftime('%Y%m%d')}-{(end_local - timedelta(days=1)).strftime('%Y%m%d')}.xlsx"
        body_rows = "".join(f"<tr><td style='padding:4px 8px'>{r['ticket_id']}</td><td style='padding:4px 8px'>{r['store']}</td><td style='padding:4px 8px'>{r['invoice_no']} · {r['invoice_date_ddmm']}</td><td style='padding:4px 8px;text-align:right'>{float(r['amount'] or 0):,.2f}</td><td style='padding:4px 8px'>{r['wrong_mode']} → {r['correct_mode']}</td><td style='padding:4px 8px'>{r['tier_label']}</td><td style='padding:4px 8px'>{r['status']}</td></tr>" for r in rows)
        html = (f"<div style='font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#111'><h3 style='margin:0 0 6px'>Payment-mode corrections · {label}</h3><p>{summary}</p>"
                + (f"<table style='border-collapse:collapse;font-size:13px'><tr style='background:#f3f4f6'><th style='padding:4px 8px;text-align:left'>Ticket</th><th style='padding:4px 8px;text-align:left'>Store</th><th style='padding:4px 8px;text-align:left'>Invoice</th><th style='padding:4px 8px'>AED</th><th style='padding:4px 8px;text-align:left'>Change</th><th style='padding:4px 8px;text-align:left'>Tier</th><th style='padding:4px 8px;text-align:left'>Status</th></tr>{body_rows}</table>" if rows else "<p>No corrections this week.</p>")
                + f"<p style='color:#666;font-size:12px'>Attached: {fname}</p></div>")
        try:
            r = await send_email_with_attachments(emails, f"Payment-mode corrections register · {label}", html, [(fname, register_excel(rows, label), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")])
        except Exception as e:  # noqa: BLE001
            r = {"success": False, "error": str(e)}
        email = {"success": bool(r.get("success")), "suppressed": bool(r.get("suppressed")), "error": r.get("error") or r.get("reason"), "to": emails, "file": fname}
    notified = [await _ping(eid, f"📒 Payment-mode corrections · {label}", summary, "", "pm_register", f"pm-register-{start_local.strftime('%Y%m%d')}", whatsapp=False, reference_type="pm_register") for eid in ids]
    await db[SETTINGS_COL].update_one({"key": "main"}, {"$set": {"pm_register_last": uae.strftime("%Y-%m-%d"), "pm_register_last_at": now.isoformat()}, "$setOnInsert": {"key": "main"}}, upsert=True)
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "pm_register", "ticket_id": None, "at": now.isoformat(), "by": requested_by or "scheduler", "period": label, "rows": len(rows), "email": email, "notified": notified})
    return {"sent": len(notified), "period": label, "rows": rows, "summary": summary, "email": email, "notified": notified}


class RunIn(BaseModel):
    dry_run: Optional[bool] = False


@router.post("/register/run-now")
async def register_run_now(body: RunIn, request: Request):
    actor = await _gate(request)
    return await run_pm_register(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


def payment_options_for_settings(s: dict) -> dict:
    return {"pm_owner_id": s.get("pm_owner_id"), "pm_finance_ids": s.get("pm_finance_ids") or ["107"], "pm_register_ids": s.get("pm_register_ids") or ["107", "007"],
            "pm_register_enabled": s.get("pm_register_enabled", True), "pm_register_day": int(s.get("pm_register_day", 0)), "pm_register_hour_uae": int(s.get("pm_register_hour_uae", 9)),
            "pm_modes": s.get("pm_modes") or DEFAULT_MODES}


__all__: List[str] = ["router", "PM_CODE", "PM_TYPE", "ensure_pm_type", "prepare", "pm_title", "pm_description", "is_pm", "can_approve", "notify_finance", "run_pm_register", "PaymentCorrectionIn",
                      "check_repeat_offender", "repeat_summary"]
