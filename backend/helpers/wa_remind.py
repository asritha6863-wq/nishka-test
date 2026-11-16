"""pt.531 — Managers reply "remind" on WhatsApp to nudge whoever is holding a pending helpdesk ticket or procurement request.
"remind TKT-… / PR-… / PO-…" → just those; plain "remind" → the item(s) in the assistant's last tickets / procurement answer
(one item → its holder, a list → everyone holding the listed items, max 12). One nudge per item every 4 hours; never to the asker."""
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from database import db
from helpers.audit import log_audit

LAST = "whatsapp_last_list"
NUDGES = "whatsapp_item_nudges"
GAP_H = 4
MAX_ITEMS = 12
OPEN_PR_POST = ("approved", "po_created", "goods_received", "invoice_submitted")
_CMD = re.compile(r"^\s*(?:pls\s+|please\s+)?(?:remind|nudge|chase|follow\s*up)\b(?!\s+me\b)", re.I)
_NUM = re.compile(r"\b(TKT|PR|PO)[-\s]?(\d{4})[-\s]?(\d{1,5})\b", re.I)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def is_remind(text: str) -> bool:
    return bool(_CMD.match(text or "")) and len(text or "") <= 160


def numbers(text: str) -> List[str]:
    out = [f"TKT-{y}-{int(n):05d}" if p.upper() == "TKT" else f"{p.upper()}-{y}-{int(n):04d}" for p, y, n in _NUM.findall(text or "")]
    return list(dict.fromkeys(out))


async def remember(eid: str, data: Dict[str, Any]) -> None:
    """After a tickets / procurement answer, keep what was listed so a later plain 'remind' knows the items."""
    intent = (data or {}).get("intent")
    if intent == "helpdesk_tickets":
        items = [data["ticket_detail"]["ticket"]] if data.get("ticket_detail") else [r.get("ticket") for r in data.get("rows") or []]
    elif intent == "procurement_status":
        items = [data["request_detail"]["number"]] if data.get("request_detail") else [r.get("number") for r in data.get("rows") or []]
    else:
        return
    items = [i for i in items if i][:MAX_ITEMS]
    if items:
        await db[LAST].update_one({"employee_id": eid}, {"$set": {"employee_id": eid, "items": items, "at": _now().isoformat()}}, upsert=True)


async def _people(ids: List[str]) -> List[Dict[str, Any]]:
    from helpers.email_settings import normalize_phone_intl
    out = []
    async for u in db.users.find({"employee_id": {"$in": [i for i in ids if i]}, "is_active": {"$ne": False}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "nationality": 1}):
        raw = u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile")
        out.append({"employee_id": u["employee_id"], "name": u.get("name") or "", "mobile": normalize_phone_intl(raw, nationality=u.get("nationality")) if raw else ""})
    return out


async def _holders(u: Dict[str, Any], num: str):
    """→ (people, text_for_them, None) or (None, None, reason)."""
    from helpers import ai_ops_status as ops
    first = (u.get("name") or "").split(" ")[0].title() or "Your manager"
    if num.startswith("TKT"):
        seen = await ops.tickets_data({}, u, num)
        if seen.get("error"):
            return None, None, "not among the tickets you can see"
        t = await db.tickets.find_one({"ticket_id": num}, {"_id": 0})
        if t.get("status") not in ops.OPEN_TICKET:
            return None, None, f"already {seen['ticket_detail']['status'].lower()}"
        ids = [t.get("pending_approval_by")] if t.get("status") == "pending_approval" else [t.get("assigned_to")]
        if not any(ids):
            return None, None, "not assigned to anyone yet"
        from routes.ticket_escalation import ticket_link
        d = seen["ticket_detail"]
        text = (f"⏰ Reminder from {first}: {num} · {d.get('store') or ''} · {d.get('title')} is waiting on you ({d.get('status')}, "
                f"{d.get('age_days') or 0:g} days). Please take it forward in Nishka One: {ticket_link(num)}")
        return await _people(ids), text, None
    seen = await ops.procurement_data({}, u, num)
    if seen.get("error"):
        return None, None, "not among the requests you can see" if "not found" in seen["error"] else seen["error"]
    d = seen["request_detail"]
    pr = await db.proc_requisitions.find_one({"number": d["number"]}, {"_id": 0, "history": 0})
    from routes import procurement as P
    from routes import procurement_alerts as alerts
    settings = await P.get_settings()
    if pr.get("status") in P.PR_STAGES:
        people = await alerts.stage_approvers(pr["status"], settings, pr)
    elif pr.get("status") in OPEN_PR_POST:
        people = await alerts.po_team(pr, settings)  # pt.532 — the category's PO owners (IT → IT), not the whole team
    else:
        return None, None, f"already {d.get('stage', '').lower()}"
    days = f", {d['days_at_stage']:g} days at this stage" if d.get("days_at_stage") else ""
    text = (f"⏰ Reminder from {first}: {d['number']} · {d.get('store') or ''} · {d.get('items') or ''} is waiting on you "
            f"({d.get('stage')}{days}). Open: {alerts.pr_link(pr['pr_id'])}")
    return [{"employee_id": p["employee_id"], "name": p.get("name") or "", "mobile": p.get("mobile") or ""} for p in people], text, None


async def _nudge_one(u: Dict[str, Any], num: str) -> str:
    from helpers.notifications import create_bulk_notifications
    from routes.whatsapp_service import send_whatsapp_text
    eid = str(u["employee_id"])
    last = await db[NUDGES].find_one({"item": num, "at": {"$gte": (_now() - timedelta(hours=GAP_H)).isoformat()}}, {"_id": 0, "at": 1}, sort=[("at", -1)])
    if last:
        return f"• {num} — already reminded at {(datetime.fromisoformat(last['at']) + timedelta(hours=4)).strftime('%H:%M')} (one reminder every {GAP_H} h)"
    people, text, why = await _holders(u, num)
    if why:
        return f"• {num} — {why}"
    others = [p for p in people if p["employee_id"] != eid]
    if not others:
        return f"• {num} — it is waiting on you"
    for p in others[:5]:
        if p["mobile"]:
            await send_whatsapp_text(p["mobile"], text, context={"module": "helpers.wa_remind", "kind": "item_nudge", "employee_id": p["employee_id"]})
    await create_bulk_notifications([p["employee_id"] for p in others[:5]], f"Reminder · {num}", text[:240], "item_nudge", "ticket" if num.startswith("TKT") else "requisition", num)
    await db[NUDGES].insert_one({"item": num, "at": _now().isoformat(), "by": eid, "to": [p["employee_id"] for p in others[:5]]})
    await log_audit(employee_id=eid, action="whatsapp_item_nudge", details=f"{num} → {', '.join(p['employee_id'] for p in others[:5])}")
    return f"• {num} → {', '.join(p['name'].title() for p in others[:5])} ✓"


async def handle(u: Dict[str, Any], text: str, management: bool) -> str:
    if not management:
        return "Reminders can be sent by managers only."
    nums = numbers(text)
    if not nums:
        last = await db[LAST].find_one({"employee_id": u["employee_id"]}, {"_id": 0})
        if not last or datetime.fromisoformat(last["at"]) < _now() - timedelta(hours=24):
            return "Ask me about pending tickets or procurement requests first, then reply *remind* — or reply *remind TKT-2026-00029* / *remind PR-2026-0159* for one item."
        nums = last["items"]
    lines = [await _nudge_one(u, n) for n in nums[:MAX_ITEMS]]
    tip = "\nTip: reply *remind TKT-…* or *remind PR-…* to nudge just one." if len(nums) > 1 else ""
    return "⏰ Reminders sent:\n" + "\n".join(lines) + tip
