# ruff: noqa: E501
"""pt.532 — Message Log (portal): every WhatsApp, e-mail and in-app message sent to one person — type, time and whether it
arrived (plain-English reason when not). Only for Super Admin, 007, portal admins and HR."""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api/message-log", tags=["message-log"])
_indexed = False
TICK_LABEL = {"read": "Read", "delivered": "Delivered", "sent": "Sent", "awaiting": "No receipt yet", "failed": "Failed", "undelivered": "Not delivered",
              "rejected": "Rejected", "suppressed": "Not sent"}
INAPP_TYPES = (("proc_", "Procurement"), ("ticket", "Helpdesk"), ("helpdesk", "Helpdesk"), ("sla_", "Walk-ins"), ("walk_in", "Walk-ins"), ("rush_", "Walk-ins"),
               ("security", "Security"), ("account_locked", "Security"), ("password", "Password"), ("payroll", "Payroll"), ("salary", "Payroll"),
               ("attendance", "Attendance"), ("duty", "Duty Roster"), ("travel", "Travel"), ("form", "Forms"), ("incentive", "Incentives"), ("gp_", "Profit warnings"),
               ("stock_turn", "Stock Turn"), ("wa_delivery", "Delivery digest"), ("ai_", "AI Briefing"), ("nexus", "Messaging provider"), ("target", "Targets"))
EMAIL_TYPES = (("new device", "Security"), ("sign-in", "Sign-in code"), ("code", "Sign-in code"), ("pr-", "Procurement"), ("po-", "Procurement"), ("requisition", "Procurement"),
               ("purchase", "Procurement"), ("tkt-", "Helpdesk"), ("ticket", "Helpdesk"), ("sales", "Daily Sales"), ("payslip", "Payroll"), ("salary", "Payroll"),
               ("travel", "Travel"), ("hotel", "Travel"), ("birthday", "HR wishes"), ("anniversary", "HR wishes"), ("expir", "Document expiry"), ("whatsapp was unavailable", "WhatsApp copy"),
               ("security", "Security"), ("report", "Reports"), ("reminder", "Reminders"))
WA_LABELS = {"Signin Security": "Sign-in code", "Login OTP": "Sign-in code", "Portal Login": "Sign-in code"}


def _wa_label(label: Any) -> str:
    lbl = str(label or "Other").replace("Ai ", "AI ")
    return WA_LABELS.get(lbl, lbl)


def can_open(actor: Optional[dict]) -> bool:
    a = actor or {}
    return str(a.get("employee_id") or "") == "007" or str(a.get("role") or "").lower() in ("superadmin", "hr") or a.get("is_admin") is True


def _gate(request: Request) -> dict:
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not can_open(actor):
        raise HTTPException(status_code=403, detail="The Message Log is only for Super Admin, 007, portal admins and HR")
    return actor


async def _ensure_indexes() -> None:
    global _indexed
    if _indexed:
        return
    await db.notifications.create_index([("recipient_employee_id", 1), ("created_at", -1)], name="notif_recipient_at")
    await db.whatsapp_send_log.create_index([("employee_id", 1), ("sent_at", -1)], name="wa_send_employee_at")
    await db.email_log.create_index([("to", 1), ("sent_at", -1)], name="email_to_at")
    _indexed = True


def _iso(v: Any) -> str:
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).isoformat()
    return str(v or "")


def _type_of(text: str, table: tuple, default: str) -> str:
    low = str(text or "").lower()
    return next((label for key, label in table if key in low), default)


def _phones(u: dict) -> Dict[str, str]:
    """{normalised number: profile field} for every mobile on the record."""
    from helpers.email_settings import normalize_phone_intl
    from routes.whatsapp_delivery import _norm
    out = {}
    for f in ("official_mobile", "mobile_number", "personal_mobile", "mobile"):
        raw = u.get(f)
        if raw:
            ph = _norm(normalize_phone_intl(raw, nationality=u.get("nationality")) or raw)
            if ph:
                out.setdefault(ph, f)
    return out


def _emails(u: dict) -> List[str]:
    return list(dict.fromkeys(str(u.get(k) or "").strip().lower() for k in ("work_email", "email", "personal_email") if "@" in str(u.get(k) or "")))


@router.get("/people")
async def people(request: Request, q: str = "", limit: int = 20):
    _gate(request)
    import re
    q = (q or "").strip()
    if len(q) < 2:
        return {"people": []}
    rx = {"$regex": re.escape(q), "$options": "i"}
    rows = await db.users.find({"$or": [{"employee_id": q}, {"name": rx}, {"employee_id": {"$regex": "^" + re.escape(q)}}]},
                               {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "role": 1, "is_active": 1}).limit(max(1, min(limit, 50))).to_list(None)
    rows.sort(key=lambda u: (u.get("employee_id") != q, u.get("is_active") is False, u.get("name") or ""))
    return {"people": [{**u, "active": u.get("is_active") is not False} for u in rows]}


async def _whatsapp_items(u: dict, since: str) -> List[dict]:
    from routes.whatsapp_delivery import SEND_LOG, plain_reason, receipts_connected, ticks_for
    phones = _phones(u)
    rows = await db[SEND_LOG].find({"sent_at": {"$gte": since}, "$or": [{"employee_id": u["employee_id"]}, {"phone": {"$in": list(phones)}}]}, {"_id": 0}).sort("sent_at", -1).to_list(600)
    rows = await ticks_for(rows, (await receipts_connected())["connected"])
    out = []
    for r in rows:
        tick = r.get("tick") or ""
        failed = tick in ("failed", "undelivered", "rejected")
        status = ("Failed — sent again later" if r.get("recovered") else "Failed — trying again" if r.get("will_retry") else TICK_LABEL.get(tick, tick.title())) if failed else TICK_LABEL.get(tick, tick.title())
        if tick == "suppressed":
            status = "Not sent — alerts switched off" if r.get("error") == "muted_by_preference" else "Not sent (preview / trial)"
        label = _wa_label(r.get("label"))
        out.append({"channel": "WhatsApp", "type": label, "kind": r.get("kind"), "title": label, "text": r.get("message") or "",
                    "at": r.get("sent_at"), "status": status, "ok": tick in ("read", "delivered", "sent"), "failed": failed and not r.get("recovered"),
                    "reason": plain_reason(r.get("tick_error") or r.get("error") or tick) if failed or tick == "suppressed" else "",
                    "to": r.get("phone_masked"), "old_number": bool(phones) and r.get("phone") not in phones, "attempt": r.get("attempt")})
    return out


async def _email_items(u: dict, since: str) -> List[dict]:
    from routes.whatsapp_delivery import plain_reason
    from routes.signin_security import EMAIL_LOG as SIGNIN_LOG
    emails = _emails(u)
    out = []
    if emails:
        async for r in db.email_log.find({"to": {"$in": emails + [e.upper() for e in emails]}, "sent_at": {"$gte": since}}, {"_id": 0}).sort("sent_at", -1).limit(400):
            ok = r.get("status") == "sent"
            subj = str(r.get("subject") or "").replace("[Nishka One]", "").strip()
            out.append({"channel": "E-mail", "type": _type_of(subj, EMAIL_TYPES, "E-mail"), "title": subj or "(no subject)", "text": "", "at": r.get("sent_at"),
                        "status": "Sent" if ok else "Failed", "ok": ok, "failed": not ok, "reason": "" if ok else plain_reason(r.get("error")),
                        "to": ", ".join(t for t in r.get("to") or [] if str(t).lower() in emails)})
    async for r in db[SIGNIN_LOG].find({"employee_id": u["employee_id"], "sent_at": {"$gte": since}}, {"_id": 0}).sort("sent_at", -1).limit(200):
        ok = bool(r.get("success"))
        status = "Sent" if ok else "Not sent (preview)" if r.get("suppressed") else "Failed"
        out.append({"channel": "E-mail", "type": "Sign-in code", "title": f"Sign-in code ({r.get('purpose') or 'login'})", "text": "(code — not stored)", "at": r.get("sent_at"),
                    "status": status, "ok": ok, "failed": not ok and not r.get("suppressed"), "reason": "" if ok else plain_reason(r.get("error") or ("suppressed" if r.get("suppressed") else "")),
                    "to": r.get("to_masked")})
    return out


async def _inapp_items(u: dict, since_dt: datetime) -> List[dict]:
    out = []
    async for n in db.notifications.find({"recipient_employee_id": u["employee_id"], "created_at": {"$gte": since_dt.replace(tzinfo=None)}},
                                         {"_id": 0, "title": 1, "message": 1, "notification_type": 1, "created_at": 1, "is_read": 1}).sort("created_at", -1).limit(400):
        read = bool(n.get("is_read"))
        out.append({"channel": "In-app", "type": _type_of(n.get("notification_type"), INAPP_TYPES, str(n.get("notification_type") or "Other").replace("_", " ").title()),
                    "kind": n.get("notification_type"), "title": n.get("title") or "", "text": n.get("message") or "", "at": _iso(n.get("created_at")),
                    "status": "Read" if read else "Not opened yet", "ok": True, "failed": False, "reason": "", "to": "App bell"})
    return out


@router.get("/person/{eid}")
async def person_log(eid: str, request: Request, days: int = 30, channel: str = "all"):
    _gate(request)
    await _ensure_indexes()
    from routes.whatsapp_delivery import _mask
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "role": 1, "is_active": 1, "nationality": 1,
                                                         "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "mobile": 1, "work_email": 1, "email": 1, "personal_email": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")
    days = max(1, min(int(days or 30), 90))
    since_dt = datetime.now(timezone.utc) - timedelta(days=days)
    since = since_dt.isoformat()
    ch = (channel or "all").lower()
    items: List[dict] = []
    if ch in ("all", "whatsapp"):
        items += await _whatsapp_items(u, since)
    if ch in ("all", "email"):
        items += await _email_items(u, since)
    if ch in ("all", "inapp"):
        items += await _inapp_items(u, since_dt)
    items.sort(key=lambda i: i["at"] or "", reverse=True)
    by_type: Dict[str, dict] = {}
    for i in items:
        t = by_type.setdefault(i["type"], {"type": i["type"], "whatsapp": 0, "email": 0, "inapp": 0})
        t[{"WhatsApp": "whatsapp", "E-mail": "email", "In-app": "inapp"}[i["channel"]]] += 1
    from routes.signin_security import _mask_email
    person = {k: u.get(k) for k in ("employee_id", "name", "designation", "branch_id", "role")}
    person.update({"active": u.get("is_active") is not False,
                   "mobiles": [{"field": f.replace("_", " "), "number": _mask(p)} for p, f in _phones(u).items()],
                   "emails": [_mask_email(e) for e in _emails(u)]})
    return {"person": person, "days": days, "channel": ch,
            "summary": {"total": len(items), "whatsapp": sum(1 for i in items if i["channel"] == "WhatsApp"), "email": sum(1 for i in items if i["channel"] == "E-mail"),
                        "inapp": sum(1 for i in items if i["channel"] == "In-app"), "failed": sum(1 for i in items if i["failed"]),
                        "old_number": sum(1 for i in items if i.get("old_number"))},
            "by_type": sorted(by_type.values(), key=lambda t: -(t["whatsapp"] + t["email"] + t["inapp"])), "items": items[:500]}


@router.get("/overview")
async def overview(request: Request, days: int = 7):
    """What type of message went to which kind of person (role) — WhatsApp + in-app, last N days."""
    _gate(request)
    days = max(1, min(int(days or 7), 30))
    since_dt = datetime.now(timezone.utc) - timedelta(days=days)
    roles = {u["employee_id"]: (u.get("role") or "employee").lower() async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "role": 1}) if u.get("employee_id")}
    grid: Dict[tuple, dict] = {}

    def add(type_: str, eid: Optional[str], channel: str, n: int) -> None:
        role = roles.get(str(eid or ""), "not staff")
        g = grid.setdefault((type_, role), {"type": type_, "role": role, "whatsapp": 0, "inapp": 0, "people": set()})
        g[channel] += n
        if eid:
            g["people"].add(str(eid))

    async for r in db.whatsapp_send_log.aggregate([{"$match": {"sent_at": {"$gte": since_dt.isoformat()}}},
                                                   {"$group": {"_id": {"l": "$label", "e": "$employee_id"}, "n": {"$sum": 1}}}]):
        add(_wa_label(r["_id"].get("l")), r["_id"].get("e"), "whatsapp", r["n"])
    async for r in db.notifications.aggregate([{"$match": {"created_at": {"$gte": since_dt.replace(tzinfo=None)}}},
                                               {"$group": {"_id": {"t": "$notification_type", "e": "$recipient_employee_id"}, "n": {"$sum": 1}}}]):
        t = r["_id"].get("t")
        add(_type_of(t, INAPP_TYPES, str(t or "Other").replace("_", " ").title()), r["_id"].get("e"), "inapp", r["n"])
    rows = sorted(({**g, "people": len(g["people"])} for g in grid.values()), key=lambda g: -(g["whatsapp"] + g["inapp"]))
    return {"days": days, "rows": rows[:200], "roles": sorted({g["role"] for g in rows})}
