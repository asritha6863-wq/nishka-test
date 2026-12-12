# ruff: noqa: E501
"""pt.317 — IT setup tickets: tick-list + sealed hand-over.

* Checklist: every setup ticket (pt.316) carries `setup_checklist[]` seeded by kind; IT ticks / edits items, the requester watches
  progress. A setup ticket cannot be resolved while an item is unticked (strict — user choice).
* Hand-over: IT resolves through `POST /setup-handover` — resolution note + login details (system, username, password/link) that are
  encrypted and stored apart from the ticket (`ticket_handovers`). Only the requester can open them (`GET /setup-handover`); IT sees
  only the meta (what systems, when, received or not). The requester taps Confirm receipt → ticket closes; details stay visible for
  7 days, then are hidden. IT can re-send a correction while the ticket awaits confirmation.
"""
import base64
import hashlib
import json
import logging
import os
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tickets", tags=["ticket-setup"])

HANDOVERS = "ticket_handovers"
VISIBLE_DAYS = 7
DEFAULT_CHECKLIST = {
    "software": ["User ID / account created", "Licence or seat assigned", "Login details shared with the user", "Access tested together with the user"],
    "hardware": ["Device received & physically checked", "OS updated, antivirus & security set", "Company apps & e-mail configured", "Printer, Wi-Fi & network set up",
                 "Teams / WhatsApp signed in", "Registered in IT Assets (tag on the device)", "Handed over to the user"],
}
DEFAULT_CHECKLIST["mixed"] = DEFAULT_CHECKLIST["hardware"][:-1] + DEFAULT_CHECKLIST["software"][:2] + ["Handed over to the user (device + logins)"]
RESOLVABLE = ("in_progress", "waiting_user", "assigned", "approved", "open", "escalated")


class ChecklistItemIn(BaseModel):
    item_id: Optional[str] = None
    label: str


class ChecklistIn(BaseModel):
    items: List[ChecklistItemIn]


class TickIn(BaseModel):
    done: bool = True


class CredentialIn(BaseModel):
    system: str
    username: Optional[str] = None
    secret: Optional[str] = None     # temporary password / licence key
    link: Optional[str] = None
    note: Optional[str] = None


class HandoverIn(BaseModel):
    resolution_notes: str
    credentials: List[CredentialIn] = []
    note: Optional[str] = None       # shown to the requester next to the details (e.g. "change the password at first login")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def new_checklist(kind: str, templates: Optional[dict] = None) -> list:
    src = (templates or {}).get(kind) or DEFAULT_CHECKLIST.get(kind, DEFAULT_CHECKLIST["hardware"])
    return [{"item_id": uuid.uuid4().hex[:8], "label": lbl, "done": False, "done_by": None, "done_by_name": None, "done_at": None} for lbl in src]


MAX_ITEMS = 30


async def setup_extras() -> dict:
    """pt.328 — per-catalogue-item extra steps + role / designation access profiles (proc_settings.setup_item_steps / setup_role_profiles)."""
    doc = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "setup_item_steps": 1, "setup_role_profiles": 1}) or {}
    return {"item_steps": {k: v for k, v in (doc.get("setup_item_steps") or {}).items() if v}, "role_profiles": doc.get("setup_role_profiles") or []}


def _norm(s) -> str:
    return " ".join(str(s or "").lower().replace("-", " ").replace("_", " ").split())


def match_items(pr: dict, items: list) -> list:
    """Catalogue items on the PR — by line.item_id first, else the item name appearing in the line description."""
    lines = pr.get("lines") or []
    by_id = {str(i.get("item_id")): i for i in items}
    hits, seen = [], set()
    for l in lines:
        it = by_id.get(str(l.get("item_id") or ""))
        if not it:
            desc = _norm(l.get("description"))
            it = next((i for i in sorted(items, key=lambda x: -len(str(x.get("name") or ""))) if _norm(i.get("name")) and _norm(i.get("name")) in desc), None)
        if it and it["item_id"] not in seen:
            seen.add(it["item_id"])
            hits.append(it)
    return hits


def match_profiles(user: Optional[dict], profiles: list) -> list:
    """Profiles whose designations (case-insensitive) or roles include the requester's."""
    if not user:
        return []
    desig, role = _norm(user.get("designation")), _norm(user.get("role"))
    out = []
    for p in profiles:
        if (desig and desig in {_norm(d) for d in (p.get("designations") or [])}) or (role and role in {_norm(r) for r in (p.get("roles") or [])}):
            out.append(p)
    return out


async def build_checklist(kind: str, pr: dict, requester: Optional[dict]) -> list:
    """Kind template + the extra steps of every catalogue item on the PR + the requester's role profile (only when the PR is for a person)."""
    templates, extras = await checklist_templates(), await setup_extras()
    items = await db.proc_items.find({"item_id": {"$in": list(extras["item_steps"].keys())}}, {"_id": 0, "item_id": 1, "name": 1}).to_list(200) if extras["item_steps"] else []
    rows = [(lbl, None) for lbl in (templates.get(kind) or DEFAULT_CHECKLIST["hardware"])]
    for it in match_items(pr, items):
        rows += [(lbl, it.get("name")) for lbl in extras["item_steps"].get(it["item_id"]) or []]
    nj = pr.get("new_joiner") or {}
    who = {"designation": nj.get("designation"), "role": ""} if nj.get("designation") else requester
    if not (pr.get("for_department") or ""):
        for p in match_profiles(who, extras["role_profiles"]):
            rows += [(lbl, p.get("name")) for lbl in (p.get("steps") or [])]
    out, seen = [], set()
    for lbl, group in rows:
        key = _norm(lbl)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append({"item_id": uuid.uuid4().hex[:8], "label": str(lbl)[:120], "group": group, "done": False, "done_by": None, "done_by_name": None, "done_at": None})
    return out[:MAX_ITEMS]


async def checklist_templates() -> dict:
    """pt.318 — IT Head-editable defaults per kind (proc_settings.setup_checklists), falling back to the code defaults."""
    doc = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "setup_checklists": 1}) or {}
    saved = doc.get("setup_checklists") or {}
    return {k: (saved.get(k) or DEFAULT_CHECKLIST[k]) for k in DEFAULT_CHECKLIST}


def progress(items: list) -> dict:
    items = items or []
    return {"done": sum(1 for i in items if i.get("done")), "total": len(items)}


def unticked(ticket: dict) -> int:
    return sum(1 for i in (ticket.get("setup_checklist") or []) if not i.get("done"))


def _fernet() -> Fernet:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise HTTPException(status_code=500, detail="Server secret missing — hand-over cannot be sealed")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(f"handover:{secret}".encode()).digest()))


async def _ticket(ticket_id: str) -> dict:
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return t


def _activity(ticket_id: str, action: str, actor: dict, details: str, old: str = "", new: str = "") -> dict:
    return {"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": action, "old_value": old, "new_value": new, "performed_by": str(actor.get("employee_id") or "system"),
            "performed_by_name": actor.get("name") or "Nishka One", "details": details, "created_at": _now()}


async def _requester(ticket: dict, request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if str(actor.get("employee_id") or "") != str(ticket.get("created_by") or ""):
        raise HTTPException(status_code=403, detail="Only the person this setup is for can open the hand-over")
    return actor


# ───────────────────────────── checklist ─────────────────────────────
@router.put("/{ticket_id}/setup-checklist")
async def edit_checklist(ticket_id: str, body: ChecklistIn, request: Request):
    """IT re-shapes the tick-list (add / rename / remove). Ticks already made survive by item_id."""
    from routes.tickets import _it_side
    t = await _ticket(ticket_id)
    actor = await _it_side(t, request)
    if t.get("status") in ("closed", "resolved", "pending_confirmation", "rejected"):
        raise HTTPException(status_code=400, detail=f"The checklist is frozen while the ticket is '{t.get('status')}'")
    old = {i["item_id"]: i for i in (t.get("setup_checklist") or [])}
    items = []
    for it in body.items:
        lbl = (it.label or "").strip()
        if not lbl:
            continue
        prev = old.get(it.item_id or "")
        items.append({**prev, "label": lbl[:120]} if prev else {"item_id": uuid.uuid4().hex[:8], "label": lbl[:120], "done": False, "done_by": None, "done_by_name": None, "done_at": None})
    if not items:
        raise HTTPException(status_code=400, detail="Keep at least one item on the list")
    if len(items) > MAX_ITEMS:
        raise HTTPException(status_code=400, detail=f"{MAX_ITEMS} items at most")
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"setup_checklist": items, "updated_at": _now()}})
    p = progress(items)
    await db.ticket_activity.insert_one(_activity(ticket_id, "checklist_edited", actor, f"Setup checklist updated — {len(items)} item(s), {p['done']} done"))
    return {"success": True, "setup_checklist": items, "progress": p}


@router.post("/{ticket_id}/setup-checklist/{item_id}")
async def tick_item(ticket_id: str, item_id: str, body: TickIn, request: Request):
    from routes.tickets import _it_side
    t = await _ticket(ticket_id)
    actor = await _it_side(t, request)
    if t.get("status") in ("closed", "rejected"):
        raise HTTPException(status_code=400, detail="This ticket is closed")
    items = t.get("setup_checklist") or []
    hit = next((i for i in items if i.get("item_id") == item_id), None)
    if not hit:
        raise HTTPException(status_code=404, detail="Checklist item not found")
    now = _now()
    hit.update({"done": bool(body.done), "done_by": str(actor.get("employee_id")) if body.done else None, "done_by_name": (actor.get("name") or "") if body.done else None,
                "done_at": now.isoformat() if body.done else None})
    # positional update — two quick ticks must not overwrite each other's work (lost update)
    await db.tickets.update_one({"ticket_id": ticket_id, "setup_checklist.item_id": item_id}, {"$set": {"setup_checklist.$": hit, "updated_at": now}})
    items = (await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "setup_checklist": 1}) or {}).get("setup_checklist") or items
    p = progress(items)
    await db.ticket_activity.insert_one(_activity(ticket_id, "checklist_ticked" if body.done else "checklist_unticked", actor,
                                                  f"{'✓' if body.done else '↺'} {hit['label']} — {p['done']}/{p['total']} done"))
    if p["done"] == p["total"] and body.done and t.get("receipt_confirmed") and t.get("status") in RESOLVABLE:   # the receiver already confirmed the device under My Assets → the last tick closes it
        await _close_received(t, t["receipt_confirmed"])
        return {"success": True, "setup_checklist": items, "progress": p, "status": "closed"}
    if p["done"] == p["total"] and body.done and t.get("created_by"):
        try:
            from helpers.notifications import create_notification
            await create_notification(title=f"{ticket_id} · setup checklist complete", message=f"IT has completed every setup step for {t.get('title') or ticket_id}. The hand-over is next.",
                                      notification_type="ticket", recipient_employee_id=t["created_by"], reference_type="ticket", reference_id=ticket_id)
        except Exception as e:  # noqa: BLE001
            logger.warning("[ticket-setup] checklist-complete note failed: %s", e)
    return {"success": True, "setup_checklist": items, "progress": p}


# ───────────────────────────── receipt confirmed under My Assets ─────────────────────────────
async def _close_received(t: dict, rc: dict) -> None:
    """The person the setup is for has the device and every setup step is ticked → the ticket closes (same closing as the app's Confirm)."""
    from routes.tickets import close_confirmed
    now = _now()
    sets = {"receipt_confirmed": rc, "updated_at": now}
    if not t.get("resolved_at"):
        sets.update({"resolved_at": now, "resolved_by": str(t.get("assigned_to") or rc.get("by") or ""), "resolved_by_name": t.get("assigned_to_name") or "",
                     "resolution_notes": t.get("resolution_notes") or f"Setup done — {rc.get('what') or 'the device'} received by {rc.get('by_name') or rc.get('by')}"})
    if t.get("handover_meta") and not (t["handover_meta"] or {}).get("received_at"):
        sets["handover_meta.received_at"] = rc.get("at")
    await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": sets})
    await close_confirmed({**t, **{k: v for k, v in sets.items() if "." not in k}}, str(rc.get("by") or ""), rc.get("by_name") or str(rc.get("by") or ""),
                          f"{rc.get('what') or 'Device'} received — confirmed under My Assets", None, via="assets")


async def receipt_confirmed(pr_id: Optional[str], eid: str, name: str, what: str) -> list:
    """The receiver confirmed a device of this purchase under My Assets → the device setup ticket raised for them closes too.
    Every setup step must still be ticked: with steps left the confirmation is kept and the last tick closes the ticket."""
    out = []
    if not pr_id or not eid:
        return out
    if await db.it_assets.count_documents({"pr_id": pr_id, "status": "pending_receipt", "pending_handover.to.employee_id": eid}):
        return out   # more devices of this purchase still wait for this person — the ticket closes with the last one
    q = {"setup_for_pr.pr_id": pr_id, "setup_for_pr.kind": {"$in": ["hardware", "mixed"]}, "created_by": eid, "status": {"$nin": ["closed", "rejected", "cancelled"]}}
    async for t in db.tickets.find(q, {"_id": 0, "attachments": 0}):
        rc = {"at": _now().isoformat(), "by": eid, "by_name": name, "what": what}
        left = unticked(t)
        if not left:
            await _close_received(t, rc)
        else:
            await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"receipt_confirmed": rc, "updated_at": _now()}})
            await db.ticket_activity.insert_one(_activity(t["ticket_id"], "receipt_confirmed", {"employee_id": eid, "name": name},
                                                          f"{name} confirmed receipt of {what} — {left} setup step{'s' if left != 1 else ''} still unticked; the ticket closes when the last one is ticked"))
            if t.get("assigned_to"):
                try:
                    from helpers.notifications import create_notification
                    await create_notification(title=f"{t['ticket_id']} · {name.split(' ')[0]} has the device", message=f"{name} confirmed receipt of {what}. Tick the remaining {left} setup step{'s' if left != 1 else ''} — the ticket then closes by itself.",
                                              notification_type="ticket", recipient_employee_id=str(t["assigned_to"]), reference_type="ticket", reference_id=t["ticket_id"])
                except Exception as e:  # noqa: BLE001
                    logger.warning("[ticket-setup] receipt note failed: %s", e)
        out.append({"ticket_id": t["ticket_id"], "closed": not left, "left": left})
    return out


# ───────────────────────────── hand-over ─────────────────────────────
@router.post("/{ticket_id}/setup-handover")
async def send_handover(ticket_id: str, body: HandoverIn, request: Request):
    """IT resolves the setup ticket: resolution note + sealed login details for the requester. Requires every checklist item ticked."""
    from routes.tickets import _it_side
    t = await _ticket(ticket_id)
    actor = await _it_side(t, request)
    if not t.get("setup_for_pr"):
        raise HTTPException(status_code=400, detail="Hand-over is for IT setup tickets")
    correction = t.get("status") in ("pending_confirmation", "resolved")
    if t.get("status") not in RESOLVABLE and not correction:
        raise HTTPException(status_code=400, detail=f"The ticket cannot be handed over while '{t.get('status')}'")
    left = unticked(t)
    if left:
        raise HTTPException(status_code=400, detail=f"{left} checklist item{'s are' if left != 1 else ' is'} still unticked — finish the setup first")
    notes = (body.resolution_notes or "").strip()
    if len(notes) < 3:
        raise HTTPException(status_code=400, detail="Add a short resolution note")
    creds = [{"system": (c.system or "").strip()[:80], "username": (c.username or "").strip()[:120] or None, "secret": (c.secret or "").strip()[:200] or None,
              "link": (c.link or "").strip()[:300] or None, "note": (c.note or "").strip()[:200] or None} for c in body.credentials if (c.system or "").strip()]
    now = _now()
    requester_id = str(t.get("created_by") or "")
    version = int((t.get("handover_meta") or {}).get("version") or 0) + 1
    sealed = bool(creds)
    if sealed:
        token = _fernet().encrypt(json.dumps({"credentials": creds, "note": (body.note or "").strip()[:400]}).encode()).decode()
        await db[HANDOVERS].update_one({"ticket_id": ticket_id}, {"$set": {"ticket_id": ticket_id, "for_employee_id": requester_id, "ciphertext": token, "version": version,
                                                                           "sealed_at": now.isoformat(), "sealed_by": str(actor.get("employee_id"))}}, upsert=True)
    else:
        await db[HANDOVERS].delete_one({"ticket_id": ticket_id})
    meta = {"version": version, "sealed": sealed, "systems": [c["system"] for c in creds], "count": len(creds), "sent_at": now.isoformat(), "by": str(actor.get("employee_id")),
            "by_name": actor.get("name") or "", "for_employee_id": requester_id, "received_at": None, "visible_until": None, "viewed_at": None, "note_public": (body.note or "").strip()[:400] if not sealed else None}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"status": "pending_confirmation", "resolution_notes": notes, "resolved_at": now, "resolved_by": str(actor.get("employee_id")),
                                                                      "handover_meta": meta, "updated_at": now}})
    what = f"{len(creds)} login detail{'s' if len(creds) != 1 else ''} sealed for {t.get('created_by_name') or requester_id}" if sealed else "no login details (nothing to seal)"
    await db.ticket_activity.insert_one(_activity(ticket_id, "handover_sent" if not correction else "handover_corrected", actor,
                                                  f"{'Hand-over re-sent' if correction else 'Hand-over sent'} — {what}. Resolution: {notes[:100]}", t.get("status"), "pending_confirmation"))
    # requester: in-app + WhatsApp nudge (never the secrets)
    try:
        from helpers.notifications import create_notification
        await create_notification(title=f"{ticket_id} · {'updated ' if correction else ''}login details ready — tap to view & confirm" if sealed else f"{ticket_id} · setup done — please confirm receipt",
                                  message=(f"IT has finished the setup for {t.get('title') or ticket_id}. Open the ticket to see your login details ({', '.join(meta['systems'])}) and confirm you received them."
                                           if sealed else f"IT has finished the setup for {t.get('title') or ticket_id}. Open the ticket and confirm receipt."),
                                  notification_type="ticket", recipient_employee_id=requester_id, reference_type="ticket", reference_id=ticket_id)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ticket-setup] requester notification failed: %s", e)
    try:
        from routes import procurement_alerts as alerts
        u = (await alerts._contacts({"employee_id": requester_id}, active_only=False) or [{}])[0]
        if u.get("mobile"):
            from routes.whatsapp_service import send_whatsapp_text
            link = f"{alerts.app_url()}/tickets/{ticket_id}"
            txt = (f"🔐 Nishka One · {ticket_id} — your IT setup is done. {'Your login details (' + ', '.join(meta['systems']) + ') are waiting in the app — ' if sealed else ''}"
                   f"open the ticket and tap Confirm receipt: {link}")
            await send_whatsapp_text(u["mobile"], txt, context={"module": "routes.ticket_setup", "kind": "handover", "ticket_id": ticket_id, "employee_id": requester_id,
                                                                "pr_id": (t.get("setup_for_pr") or {}).get("pr_id")})
    except Exception as e:  # noqa: BLE001
        logger.warning("[ticket-setup] WhatsApp nudge failed: %s", e)
    return {"success": True, "status": "pending_confirmation", "handover_meta": meta}


@router.get("/{ticket_id}/setup-handover")
async def open_handover(ticket_id: str, request: Request):
    """The requester opens the sealed details (first view is logged). Hidden 7 days after they confirm receipt."""
    t = await _ticket(ticket_id)
    actor = await _requester(t, request)
    meta = t.get("handover_meta") or {}
    if not meta.get("sealed"):
        raise HTTPException(status_code=404, detail="No login details were sealed for this ticket")
    vu = meta.get("visible_until")
    if vu and vu < _now().isoformat():
        raise HTTPException(status_code=410, detail=f"These details were hidden on {datetime.fromisoformat(vu).strftime('%d/%m/%Y')} — ask IT to re-send them if you still need them")
    doc = await db[HANDOVERS].find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="No login details were sealed for this ticket")
    try:
        data = json.loads(_fernet().decrypt(doc["ciphertext"].encode()).decode())
    except InvalidToken:
        raise HTTPException(status_code=500, detail="The sealed details could not be opened — ask IT to re-send them")
    if not meta.get("viewed_at"):
        now = _now()
        await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"handover_meta.viewed_at": now.isoformat()}})
        await db.ticket_activity.insert_one(_activity(ticket_id, "handover_viewed", actor, f"{actor.get('name') or actor.get('employee_id')} opened the login details"))
    return {"credentials": data.get("credentials") or [], "note": data.get("note") or "", "sent_at": meta.get("sent_at"), "by_name": meta.get("by_name"),
            "received_at": meta.get("received_at"), "visible_until": vu, "version": meta.get("version")}


@router.post("/{ticket_id}/setup-handover/confirm")
async def confirm_handover(ticket_id: str, request: Request):
    """One tap: the requester confirms receipt → ticket closes; sealed details stay readable for 7 days."""
    from routes.tickets import confirm_ticket
    t = await _ticket(ticket_id)
    actor = await _requester(t, request)
    if t.get("status") not in ("pending_confirmation", "resolved"):
        raise HTTPException(status_code=400, detail="Nothing to confirm yet — IT has not handed this over")
    now = _now()
    meta = t.get("handover_meta") or {}
    sealed = bool(meta.get("sealed"))
    await confirm_ticket(ticket_id, confirmed_by=str(actor.get("employee_id")), feedback="Setup received — confirmed in one tap", rating=5)
    upd = {"handover_meta.received_at": now.isoformat(), "handover_meta.visible_until": (now + timedelta(days=VISIBLE_DAYS)).isoformat() if sealed else None, "updated_at": now}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": upd})
    await db.ticket_activity.insert_one(_activity(ticket_id, "handover_received", actor,
                                                  f"Receipt confirmed by {actor.get('name') or actor.get('employee_id')}" + (f" — login details stay visible until {(now + timedelta(days=VISIBLE_DAYS)).strftime('%d/%m/%Y')}" if sealed else ""),
                                                  t.get("status"), "closed"))
    return {"success": True, "status": "closed", "visible_until": upd["handover_meta.visible_until"]}


async def purge_expired_handovers() -> int:
    """Housekeeping: drop ciphertext once the 7-day window is over (the ticket keeps only the meta)."""
    now_iso = _now().isoformat()
    ids = [t["ticket_id"] async for t in db.tickets.find({"handover_meta.visible_until": {"$ne": None, "$lt": now_iso}}, {"_id": 0, "ticket_id": 1})]
    if not ids:
        return 0
    r = await db[HANDOVERS].delete_many({"ticket_id": {"$in": ids}})
    return r.deleted_count


@router.post("/{ticket_id}/setup-handover/password-changed")
async def password_changed(ticket_id: str, request: Request):
    """pt.318 — the requester says "I changed my password": the temporary login is retired — sealed details are hidden at once
    and IT (assignee + the person who handed over) is told."""
    t = await _ticket(ticket_id)
    actor = await _requester(t, request)
    meta = t.get("handover_meta") or {}
    if not meta.get("sealed"):
        raise HTTPException(status_code=400, detail="No temporary login was handed over on this ticket")
    if meta.get("password_changed_at"):
        return {"success": True, "already": True, "password_changed_at": meta["password_changed_at"]}
    now = _now()
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"handover_meta.password_changed_at": now.isoformat(), "handover_meta.visible_until": now.isoformat(), "updated_at": now}})
    await db[HANDOVERS].delete_one({"ticket_id": ticket_id})
    await db.ticket_activity.insert_one(_activity(ticket_id, "handover_password_changed", actor, f"{actor.get('name') or actor.get('employee_id')} changed the temporary password — login retired, sealed details hidden"))
    try:
        from helpers.notifications import create_notification
        for rid in {t.get("assigned_to"), meta.get("by")} - {None, "", str(actor.get("employee_id"))}:
            await create_notification(title=f"{ticket_id} · temporary login retired", message=f"{actor.get('name') or actor.get('employee_id')} has changed the password for {', '.join(meta.get('systems') or [])}. The temporary login you handed over is no longer in use.",
                                      notification_type="ticket", recipient_employee_id=rid, reference_type="ticket", reference_id=ticket_id)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ticket-setup] password-changed note failed: %s", e)
    return {"success": True, "password_changed_at": now.isoformat()}


# ───────────────────────────── checklist templates (IT Head) ─────────────────────────────
class RoleProfileIn(BaseModel):
    profile_id: Optional[str] = None
    name: str
    designations: List[str] = []
    roles: List[str] = []
    steps: List[str] = []
    kit: List[dict] = []   # pt.329 — [{item_id, qty}] catalogue items a new joiner with this role gets


class TemplatesIn(BaseModel):
    software: Optional[List[str]] = None
    hardware: Optional[List[str]] = None
    mixed: Optional[List[str]] = None
    item_steps: Optional[Dict[str, List[str]]] = None   # pt.328 — {item_id: [labels]}; [] removes
    role_profiles: Optional[List[RoleProfileIn]] = None  # pt.328 — full replacement list


async def is_it_head(eid: str) -> bool:
    """The IT & Electronics Category Head(s) and the helpdesk IT head (routing level_2)."""
    cat = await db.proc_categories.find_one({"category_id": "it"}, {"_id": 0, "owner_ids": 1}) or {}
    routing = await db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0}) or {}
    heads = {str(x) for x in (cat.get("owner_ids") or [])} | {str((routing.get("level_2") or {}).get("employee_id") or "")}
    return str(eid or "") in heads


async def _can_edit_templates(request: Request) -> dict:
    """SuperAdmin / procurement admins and the IT head(s)."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    eid = str(actor.get("employee_id") or "")
    if (actor.get("role") or "").lower() == "superadmin" or await is_it_head(eid):
        return actor
    from routes.procurement import _ctx
    _a, _s, caps = await _ctx(request)
    if caps.get("admin"):
        return actor
    raise HTTPException(status_code=403, detail="Only the IT Head or an admin can change the default setup checklists")


async def clean_role_profiles(raw: list) -> list:
    """Validated, normalised role profiles (shared by Settings and the HR kit editor, pt.338). Starter kits keep their `seeded` flag."""
    cur = (await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "setup_role_profiles": 1}) or {}).get("setup_role_profiles") or []
    seeded_ids = {p.get("profile_id") for p in cur if p.get("seeded")}
    profiles, seen = [], set()
    for p in raw[:20]:
        if isinstance(p, dict):
            p = RoleProfileIn(**p)
        name = (p.name or "").strip()[:60]
        desigs = sorted({str(d).strip() for d in (p.designations or []) if str(d).strip()})
        roles = sorted({str(r).strip().lower() for r in (p.roles or []) if str(r).strip()})
        steps = [str(x).strip()[:120] for x in (p.steps or []) if str(x).strip()]
        if not name:
            raise HTTPException(status_code=400, detail="Every access profile needs a name")
        if not desigs and not roles:
            raise HTTPException(status_code=400, detail=f"Profile '{name}': pick at least one designation or role it applies to")
        if not steps:
            raise HTTPException(status_code=400, detail=f"Profile '{name}': add at least one access / step")
        if len(steps) > 15:
            raise HTTPException(status_code=400, detail=f"Profile '{name}': 15 steps at most")
        if name.lower() in seen:
            raise HTTPException(status_code=400, detail=f"Duplicate profile name '{name}'")
        seen.add(name.lower())
        kit, kseen = [], set()
        for k in (p.kit or [])[:15]:
            iid = str((k or {}).get("item_id") or "").strip()
            try:
                raw_q = (k or {}).get("qty")
                qty = 1.0 if raw_q is None or raw_q == "" else float(raw_q)
            except (TypeError, ValueError):
                qty = 0
            if not iid or iid in kseen:
                continue
            if not (1 <= qty <= 50):
                raise HTTPException(status_code=400, detail=f"Profile '{name}': kit quantities must be 1–50")
            if not await db.proc_items.find_one({"item_id": iid}, {"_id": 1}):
                raise HTTPException(status_code=400, detail=f"Profile '{name}': unknown catalogue item in the kit")
            kseen.add(iid)
            kit.append({"item_id": iid, "qty": qty})
        pid = (p.profile_id or "").strip() or uuid.uuid4().hex[:8]
        profiles.append({"profile_id": pid, "name": name, "designations": desigs, "roles": roles, "steps": steps, "kit": kit, **({"seeded": True} if pid in seeded_ids else {})})
    return profiles


@router.get("/setup/checklist-templates")
async def get_templates(request: Request):
    from helpers.session_auth import current_actor
    if not current_actor(request):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    can = True
    try:
        await _can_edit_templates(request)
    except HTTPException:
        can = False
    doc = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "setup_checklists": 1, "setup_checklists_updated": 1}) or {}
    extras = await setup_extras()
    items = await db.proc_items.find({"category": {"$in": ["it"]}, "is_active": {"$ne": False}}, {"_id": 0, "item_id": 1, "code": 1, "name": 1}).sort("name", 1).to_list(300)
    known = {i["item_id"] for i in items}
    # items that have steps but were deactivated / moved still show so the steps stay editable
    extra_items = await db.proc_items.find({"item_id": {"$in": [k for k in extras["item_steps"] if k not in known]}}, {"_id": 0, "item_id": 1, "code": 1, "name": 1}).to_list(100)
    designations = sorted({str(d).strip() for d in await db.users.distinct("designation", {"is_active": {"$ne": False}}) if d and str(d).strip()})
    all_items = await db.proc_items.find({"is_active": {"$ne": False}}, {"_id": 0, "item_id": 1, "name": 1, "category": 1, "unit": 1, "default_price": 1}).sort([("category", 1), ("name", 1)]).to_list(500)
    roles = sorted({str(r) for r in await db.users.distinct("role", {"is_active": {"$ne": False}}) if r})
    return {"templates": await checklist_templates(), "defaults": DEFAULT_CHECKLIST, "custom": {k: bool((doc.get("setup_checklists") or {}).get(k)) for k in DEFAULT_CHECKLIST},
            "updated": doc.get("setup_checklists_updated"), "can_edit": can, "kind_labels": {"software": "User ID / software access", "hardware": "Device setup & hand-over", "mixed": "Device + software access"},
            "item_steps": extras["item_steps"], "items": items + extra_items, "role_profiles": extras["role_profiles"], "designations": designations, "roles": roles, "max_items": MAX_ITEMS,
            "all_items": all_items}


@router.put("/setup/checklist-templates")
async def put_templates(body: TemplatesIn, request: Request):
    """Replace the default list(s). An empty list for a kind restores the code default. Existing tickets keep their own lists.
    pt.328 — `item_steps` merges per item ([] removes); `role_profiles` replaces the whole list."""
    actor = await _can_edit_templates(request)
    doc = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "setup_checklists": 1, "setup_item_steps": 1, "setup_role_profiles": 1}) or {}
    cur = doc.get("setup_checklists") or {}
    for kind in DEFAULT_CHECKLIST:
        items = getattr(body, kind)
        if items is None:
            continue
        clean = [str(x).strip()[:120] for x in items if str(x).strip()]
        if len(clean) > 25:
            raise HTTPException(status_code=400, detail="25 items at most per list")
        if clean:
            cur[kind] = clean
        else:
            cur.pop(kind, None)
    upd = {"setup_checklists": cur}
    if body.item_steps is not None:
        steps = dict(doc.get("setup_item_steps") or {})
        for item_id, labels in body.item_steps.items():
            clean = [str(x).strip()[:120] for x in (labels or []) if str(x).strip()]
            if len(clean) > 15:
                raise HTTPException(status_code=400, detail="15 extra steps at most per item")
            if clean:
                if not await db.proc_items.find_one({"item_id": str(item_id)}, {"_id": 1}):
                    raise HTTPException(status_code=400, detail="Unknown catalogue item")
                steps[str(item_id)] = clean
            else:
                steps.pop(str(item_id), None)
        upd["setup_item_steps"] = steps
    if body.role_profiles is not None:
        upd["setup_role_profiles"] = await clean_role_profiles(body.role_profiles)
    await db.proc_settings.update_one({"key": "main"}, {"$set": {**upd, "setup_checklists_updated": {"at": _now().isoformat(), "by": str(actor.get("employee_id")), "name": actor.get("name") or ""}}}, upsert=True)
    return await get_templates(request)


@router.post("/setup/checklist-preview")
async def preview_checklist(body: dict, request: Request):
    """pt.328 — what list a setup ticket WOULD get: {kind, lines:[{item_id, description}], for_employee_id, for_department}."""
    from helpers.session_auth import current_actor
    if not current_actor(request):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    kind = str(body.get("kind") or "hardware").lower()
    if kind not in DEFAULT_CHECKLIST:
        raise HTTPException(status_code=400, detail="kind must be software, hardware or mixed")
    pr = {"lines": body.get("lines") or [], "for_department": body.get("for_department") or ""}
    eid = str(body.get("for_employee_id") or "")
    user = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "role": 1}) if eid else None
    if not user and body.get("designation"):
        user = {"employee_id": None, "name": body.get("name") or "new joiner", "designation": str(body["designation"]), "role": ""}
    if body.get("new_joiner"):
        pr["new_joiner"] = body["new_joiner"]
    items = await build_checklist(kind, pr, user)
    return {"kind": kind, "for": user, "items": [{"label": i["label"], "group": i.get("group")} for i in items], "total": len(items)}
