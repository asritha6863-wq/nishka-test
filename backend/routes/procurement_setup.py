# ruff: noqa: E501
"""pt.316 — IT setup tickets from procurement.

An approved IT & Electronics purchase automatically opens a Helpdesk ticket for the follow-up IT work
(user IDs / software access, device setup & hand-over) — straight to the IT assignee, linked both ways.
The requester, procurement, the Category Head or IT can raise further setup tickets from the request."""
import logging
import re
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-setup"])

SETUP_CATEGORY_IDS = ("it",)
SETUP_TYPES = [
    {"code": "ITH014", "name": "New user ID / software access setup", "priority": "medium", "sla_hours": 24},
    {"code": "ITH015", "name": "New device setup & hand-over", "priority": "medium", "sla_hours": 24},
]
KIND_TYPE = {"software": "ITH014", "hardware": "ITH015", "mixed": "ITH015"}
KIND_LABEL = {"software": "User ID / software access", "hardware": "Device setup & hand-over", "mixed": "Device setup + software access"}
_SOFTWARE_RE = re.compile(r"\b(licen[cs]es?|subscriptions?|software|saas|user ?ids?|user accounts?|accounts?|seats?|cloud|e-?mail|domain|hosting|antivirus|microsoft|office ?365|m365|zoho|tally|erp|crm|adobe|autocad|workspace|renewal|modules?|apps?|login|portal access)\b", re.I)
_SETUP_STATUSES = ("approved", "po_created", "goods_received", "invoice_submitted", "bill_cleared", "closed")


class SetupTicketIn(BaseModel):
    kind: Optional[str] = None       # software | hardware | mixed (auto-detected when blank)
    details: str                     # what IT must do — e.g. "User IDs for Rahul and Priya on Zoho Books"
    title: Optional[str] = None


def _now_dt() -> datetime:
    return datetime.now(timezone.utc)


def classify(pr: dict) -> str:
    """software (all lines look like licences / accounts) · hardware (none do) · mixed."""
    lines = [str(l.get("description") or "") for l in (pr.get("lines") or [])]
    hits = [bool(_SOFTWARE_RE.search(t)) for t in lines]
    if lines and all(hits):
        return "software"
    if any(hits) or (not lines and _SOFTWARE_RE.search(pr.get("justification") or "")):
        return "mixed"
    return "hardware"


def eligible(pr: dict) -> bool:
    return (pr.get("request_type") or "purchase") == "purchase" and (pr.get("category_id") or "") in SETUP_CATEGORY_IDS


def _items(pr: dict, n: int = 3) -> str:
    lines = pr.get("lines") or []
    s = ", ".join(f"{l.get('description')} × {float(l.get('qty') or 0):g}" for l in lines[:n])
    return s + (f" (+{len(lines) - n} more)" if len(lines) > n else "")


async def ensure_setup_types() -> None:
    """Idempotent: the two setup ticket types live under the IT & Hardware helpdesk category."""
    cat = await db.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0, "types.code": 1})
    if not cat:
        from routes.tickets import get_categories_from_db
        await get_categories_from_db()
        cat = await db.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0, "types.code": 1}) or {}
    have = {t.get("code") for t in (cat.get("types") or [])}
    missing = [t for t in SETUP_TYPES if t["code"] not in have]
    if missing:
        await db.ticket_categories.update_one({"category_id": "it_hardware"}, {"$push": {"types": {"$each": missing}}, "$set": {"updated_at": _now_dt().isoformat()}})


def _linked_pr(pr: dict, label: str) -> dict:
    from routes.procurement import _r2
    return {"pr_id": pr["pr_id"], "number": pr["number"], "status": pr["status"], "status_label": label, "est_total": _r2(pr.get("est_total")),
            "po_number": pr.get("po_number"), "note": "", "updated_at": _now_dt().isoformat()}


async def create_setup_ticket(pr: dict, actor: dict, settings: dict, *, kind: Optional[str] = None, details: str = "", title: Optional[str] = None, auto: bool = False) -> dict:
    """Open the Helpdesk ticket for this request's IT setup work and link it to the PR. Returns the PR-side ref."""
    from routes.tickets import create_ticket, TicketCreate
    from routes.procurement import _pr_status_label, _hist, _who, _now
    from routes import procurement_alerts as alerts
    from helpers.notifications import create_notification
    await ensure_setup_types()
    kind = (kind or "").lower() if (kind or "").lower() in KIND_TYPE else classify(pr)
    requester = pr.get("requested_by") or {}
    # pt.333 — the ticket belongs to the person the item is FOR (hand-over, "Received", role profile); the requester is named in the text
    fe = pr.get("for_employee") or {}
    req_id = str(fe.get("employee_id") or requester.get("employee_id") or actor.get("employee_id") or "")
    creator = req_id if await db.users.find_one({"employee_id": req_id, "is_active": {"$ne": False}}, {"_id": 1}) else str(actor.get("employee_id"))
    nj = pr.get("new_joiner") or {}
    for_label = (f"new joiner {nj.get('name')} ({nj.get('designation')})" + (f", starts {nj['start_date_ddmm']}" if nj.get("start_date_ddmm") else "")) if nj.get("designation") else \
        (f"{fe['name']} ({fe['employee_id']})" + (f", {fe['designation']}" if fe.get("designation") else "")) if fe.get("name") else \
        (pr.get("for_department") or "").title() + " department" if pr.get("for_department") else (requester.get("name") or "the requester")
    items = _items(pr)
    if not title:
        title = (f"User ID / software access — {items} — for {for_label}" if kind == "software"
                 else f"Set up & hand over {items} — for {for_label}" + (" (incl. user IDs / software access)" if kind == "mixed" else ""))
    todo = {"software": "Create the user IDs / licences, assign access and share the login details with the people concerned.",
            "hardware": "Once the item is delivered: prepare it (OS, company apps, e-mail, security), register it in IT Assets and hand it over.",
            "mixed": "Once delivered: set up the device(s), create the user IDs / software access needed and hand everything over."}[kind]
    desc = "\n".join(x for x in [
        f"Setup work for purchase request {pr['number']} ({pr.get('category_name') or 'IT & Electronics'}) — {pr.get('branch')}.",
        f"Items: {items}.",
        f"For: {for_label}. Requested by {requester.get('name') or requester.get('employee_id')} ({requester.get('employee_id') or req_id}).",
        f"Needed by: {pr['needed_by']}." if pr.get("needed_by") else "",
        f"Justification: {pr['justification']}" if pr.get("justification") else "",
        "", (details or "").strip() or todo,
        "", ("Raised automatically when the purchase was approved." if auto else f"Raised from the purchase request by {actor.get('name') or actor.get('employee_id')}."),
        "The ticket mirrors the purchase progress (PO · goods received · closed); resolve it once the setup is done."] if x is not None)
    store_id = str(pr.get("branch") or "HO")
    if not await db.branches.find_one({"branch_id": store_id}, {"_id": 1}):
        store_id = "HO"
    prio = "high" if (pr.get("priority") or "") in ("high", "urgent", "critical") else None
    body = TicketCreate(title=title[:160], description=desc, category="it_hardware", type_code=KIND_TYPE[kind], priority=prio, store_id=store_id,
                        device_name=items[:120] if kind != "software" else None, for_employee={"employee_id": creator})
    res = await create_ticket(body, created_by=creator)
    t = res["ticket"]
    now = _now_dt()
    routing = await db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0}) or {}
    from routes.ticket_type_route import level_1_person   # pt.639 — several Level 1 people share the new tickets
    l1, l2 = await level_1_person(routing, t), routing.get("level_2") or {}
    label = _pr_status_label(pr)
    upd = {"linked_pr": _linked_pr(pr, label), "setup_for_pr": {"pr_id": pr["pr_id"], "number": pr["number"], "kind": kind, "kind_label": KIND_LABEL[kind], "auto": auto, "by": _who(actor), "at": _now()},
           "tags": ["setup", kind], "updated_at": now}
    from routes.ticket_setup import build_checklist  # pt.317/318/328 — kind template + per-item steps + the requester's role profile
    req_user = await db.users.find_one({"employee_id": req_id}, {"_id": 0, "employee_id": 1, "designation": 1, "role": 1}) if req_id else None
    upd["setup_checklist"] = await build_checklist(kind, pr, req_user)
    # setup work goes straight to IT — no store / HOD approval round-trip (the purchase itself was approved)
    if t.get("status") in ("pending_approval", "open"):
        upd.update({"status": "assigned" if l1.get("employee_id") else "open", "pending_approval_by": None, "pending_approval_by_name": None, "approved_at": now, "approved_by": "system"})
        if l1.get("employee_id"):
            upd.update({"assigned_to": l1["employee_id"], "assigned_to_name": l1.get("employee_name") or "", "assigned_at": now, "assigned_by": "system", "escalation_level": 1})
    # due date: the request's needed-by when it is later than the type SLA (hardware waits for delivery anyway)
    nb = pr.get("needed_by")
    if nb:
        try:
            due = datetime.fromisoformat(str(nb)[:10]).replace(hour=19, minute=59, tzinfo=timezone.utc)
            if due > t.get("sla_resolution_due", now):
                upd["sla_resolution_due"] = due
        except ValueError:
            pass
    elif kind != "software":
        upd["sla_resolution_due"] = now + timedelta(days=7)
    await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": upd})
    t.update(upd)
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "setup_from_procurement", "old_value": "", "new_value": pr["number"],
                                         "performed_by": "system" if auto else str(actor.get("employee_id") or ""), "performed_by_name": "Nishka One" if auto else (actor.get("name") or ""),
                                         "details": f"IT setup task for {pr['number']} ({KIND_LABEL[kind]}) — {'raised automatically on approval' if auto else 'raised from the purchase request'}"
                                                    + (f"; sent straight to IT ({l1.get('employee_name')})" if l1.get("employee_name") else ""), "created_at": now})
    ref = {"ticket_id": t["ticket_id"], "ticket_number": t["ticket_number"], "kind": kind, "kind_label": KIND_LABEL[kind], "title": t["title"], "auto": auto,
           "by": _who(actor) if not auto else {"employee_id": "system", "name": "Nishka One"}, "at": _now(), "assigned_to": t.get("assigned_to"), "assigned_to_name": t.get("assigned_to_name")}
    await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$push": {"setup_tickets": ref, "history": _hist(ref["by"], "setup_ticket_raised", f"{t['ticket_number']} · {KIND_LABEL[kind]}" + (f" → {t.get('assigned_to_name')}" if t.get("assigned_to_name") else ""))}, "$set": {"updated_at": _now()}})
    # tell IT (assignee + IT head) and the requester
    it_ids = [x for x in {t.get("assigned_to"), l1.get("employee_id"), l2.get("employee_id")} if x]
    people = await alerts._contacts({"employee_id": {"$in": it_ids}}) if it_ids else []
    if not people:
        people = await alerts._contacts({"department": {"$regex": "^IT$", "$options": "i"}})
    if people:
        head = f"🛠 IT setup task · {t['ticket_number']}"
        lead = f"{pr['number']} ({items}) is approved — {KIND_LABEL[kind].lower()} for {for_label}. {('Note: ' + details.strip()) if details.strip() else todo}"
        link = f"{alerts.app_url()}/tickets/{t['ticket_id']}"
        html = alerts._html(head, lead, alerts._pr_rows(pr) + [("Ticket", t["ticket_number"]), ("Setup", KIND_LABEL[kind])], "Open ticket", link, "#0F766E")
        alerts.kick(alerts._dispatch(kind="setup_ticket", pr=pr, people=people, wa_text=f"{head} · {pr.get('branch')} | {lead} | Open: {link}", subject=f"[Nishka One] {head} — {pr['number']}", html=html, settings=settings,
                                     notif_title=head[:80], notif_type="ticket", ref=("ticket", t["ticket_id"]), exclude_id=str(actor.get("employee_id") or "") if not auto else None))
    if req_id and (auto or req_id != str(actor.get("employee_id") or "")):
        try:
            await create_notification(title=f"{t['ticket_number']} · IT setup ticket for {pr['number']}", message=f"IT will handle the {KIND_LABEL[kind].lower()} for {items}" + (f" — with {t['assigned_to_name']}" if t.get("assigned_to_name") else "") + ". Track it under My Tickets.",
                                      notification_type="ticket", recipient_employee_id=req_id, reference_type="ticket", reference_id=t["ticket_id"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[proc-setup] requester notification failed: %s", e)
    return ref


async def auto_on_approved(pr: dict, actor: dict, settings: dict) -> Optional[dict]:
    """Called when a request reaches 'approved': one automatic setup ticket per eligible IT purchase (ticket-born requests already have their ticket)."""
    if not settings.get("auto_setup_tickets", True) or not eligible(pr) or pr.get("ticket_id"):
        return None
    if any(r.get("auto") for r in (pr.get("setup_tickets") or [])):
        return None
    try:
        return await create_setup_ticket(pr, actor, settings, auto=True)
    except Exception as e:  # noqa: BLE001
        logger.warning("[proc-setup] auto setup ticket failed for %s: %s", pr.get("number"), e)
        return None


async def mirror(pr: dict, event: str, actor: dict, note: str = "") -> None:
    """Keep every setup ticket's 'Purchase Request' block in step with the request; goods received → IT may start; cancelled → ticket closes."""
    refs = pr.get("setup_tickets") or []
    if not refs:
        return
    from routes.procurement import _pr_status_label
    now = _now_dt()
    label = _pr_status_label(pr)
    if event == "goods_received":
        label = f"Goods received — {pr.get('po_number') or 'PO'} · ready to set up"
    for ref in refs:
        t = await db.tickets.find_one({"ticket_id": ref["ticket_id"]}, {"_id": 0, "status": 1, "sla_resolution_due": 1, "created_by": 1, "assigned_to": 1})
        if not t:
            continue
        upd = {"linked_pr": _linked_pr(pr, label), "updated_at": now}
        open_ = t.get("status") not in ("resolved", "closed", "rejected")
        detail = f"{pr['number']}: {label}"
        if event == "goods_received" and open_:
            due = t.get("sla_resolution_due")
            if due is not None and due.tzinfo is None:
                due = due.replace(tzinfo=timezone.utc)
            upd["sla_resolution_due"] = max(due or now, now + timedelta(hours=24))
            await db.ticket_comments.insert_one({"comment_id": str(uuid.uuid4()), "ticket_id": ref["ticket_id"], "comment": f"Goods received for {pr['number']}{(' — ' + note.strip()) if (note or '').strip() else ''}. The item is available — please complete the setup / hand-over and resolve this ticket.",
                                                 "comment_type": "procurement", "created_by": "system", "created_by_name": "Nishka One", "created_by_role": "system", "is_internal": False, "attachments": [], "created_at": now})
            for rid in {t.get("assigned_to")} - {None, ""}:
                try:
                    from helpers.notifications import create_notification
                    await create_notification(title=f"{ref['ticket_number']} · item delivered — set up now", message=f"{pr['number']}: {_items(pr)} received at {pr.get('branch')}. Complete the setup and hand-over.",
                                              notification_type="ticket", recipient_employee_id=rid, reference_type="ticket", reference_id=ref["ticket_id"])
                except Exception as e:  # noqa: BLE001
                    logger.warning("[proc-setup] delivered notification failed: %s", e)
        elif event in ("cancelled", "rejected") and open_:
            upd.update({"status": "closed", "closed_at": now, "resolved_at": now, "resolved_by": "system", "resolution_notes": f"{pr['number']} was {event} — no setup needed"})
            detail = f"{pr['number']} {event} — setup ticket closed"
        await db.tickets.update_one({"ticket_id": ref["ticket_id"]}, {"$set": upd})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ref["ticket_id"], "action": f"procurement_{event}", "old_value": "", "new_value": pr.get("status"),
                                             "performed_by": str(actor.get("employee_id") or "system"), "performed_by_name": actor.get("name") or "Nishka One", "details": detail, "created_at": now})


async def enrich(pr: dict, actor: dict, caps: dict) -> None:
    """GET /requisitions/{id}: live ticket status per setup ticket + whether THIS person may raise one."""
    from routes import procurement_alerts as alerts
    refs = pr.get("setup_tickets") or []
    if refs:
        ids = [r["ticket_id"] for r in refs]
        live = {t["ticket_id"]: t async for t in db.tickets.find({"ticket_id": {"$in": ids}}, {"_id": 0, "ticket_id": 1, "status": 1, "assigned_to": 1, "assigned_to_name": 1, "resolved_at": 1, "resolution_notes": 1, "type_name": 1, "setup_checklist": 1, "handover_meta": 1})}
        from routes.tickets import TICKET_STATUSES
        from routes.ticket_setup import progress
        for r in refs:
            t = live.get(r["ticket_id"]) or {}
            hm = t.get("handover_meta") or {}
            r.update({"status": t.get("status") or "unknown", "status_label": TICKET_STATUSES.get(t.get("status") or "", {}).get("label", t.get("status") or "—"),
                      "assigned_to": t.get("assigned_to") or r.get("assigned_to"), "assigned_to_name": t.get("assigned_to_name") or r.get("assigned_to_name"), "resolved_at": t.get("resolved_at").isoformat() if hasattr(t.get("resolved_at"), "isoformat") else t.get("resolved_at"),
                      "resolution_notes": t.get("resolution_notes"), "url": f"{alerts.app_url()}/tickets/{r['ticket_id']}",
                      "checklist": progress(t.get("setup_checklist") or []),  # pt.317
                      "handover": {"sealed": bool(hm.get("sealed")), "systems": hm.get("systems") or [], "sent_at": hm.get("sent_at"), "received_at": hm.get("received_at")} if hm else None})
    eid = str(actor.get("employee_id") or "")
    dept = (actor.get("department") or "").upper()
    it_side = dept == "IT" or eid in [str(x) for x in (pr.get("category_owner_ids") or []) + (pr.get("tech_validator_ids") or [])]
    pr["setup"] = {"eligible": eligible(pr), "kind": classify(pr) if eligible(pr) else None,
                   "can_raise": eligible(pr) and pr.get("status") in _SETUP_STATUSES and bool(pr.get("requested_by", {}).get("employee_id") == eid or caps["procurement"] or caps["admin"] or it_side)}


@router.post("/requisitions/{pr_id}/setup-ticket")
async def raise_setup_ticket(pr_id: str, body: SetupTicketIn, request: Request):
    """Requester / procurement / Category Head / IT raise an (additional) IT setup ticket for an approved IT purchase."""
    from routes.procurement import _ctx, _get_pr, get_requisition, _audit
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    if not eligible(pr):
        raise HTTPException(status_code=400, detail="Setup tickets are raised for IT & Electronics purchases only")
    if pr.get("status") not in _SETUP_STATUSES:
        raise HTTPException(status_code=400, detail="The purchase must be approved before IT setup work can be ticketed")
    await enrich(pr, actor, caps)
    if not pr["setup"]["can_raise"]:
        raise HTTPException(status_code=403, detail="Only the requester, procurement, the Category Head or IT can raise a setup ticket for this request")
    details = (body.details or "").strip()
    if len(details) < 5:
        raise HTTPException(status_code=400, detail="Tell IT what to set up (e.g. which users need an ID, which software)")
    if body.kind and body.kind.lower() not in KIND_TYPE:
        raise HTTPException(status_code=400, detail="kind must be software, hardware or mixed")
    ref = await create_setup_ticket(pr, actor, settings, kind=body.kind, details=details, title=(body.title or "").strip() or None)
    await _audit(actor, "setup_ticket_raised", "requisition", pr_id, pr["number"], f"{ref['ticket_number']} · {ref['kind_label']}", pr["branch"])
    out = await get_requisition(pr_id, request)
    out["raised"] = ref
    return out
