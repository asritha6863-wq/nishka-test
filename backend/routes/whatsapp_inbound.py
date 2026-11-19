"""pt.463 — Briefing replies: a director answers the morning-briefing WhatsApp with a question → Claude answers
(same branch scope as the app) → the reply goes back on WhatsApp.

Inbound text arrives on the existing provider webhook (/api/whatsapp/engati/delivery-webhook and the Nexus alias);
`extract_inbound_messages()` understands the Meta Cloud shape (entry[].changes[].value.messages[]) and the flat
shapes BSPs use ({from|sender|mobile, text|body|message, id}). The sender must be an active employee whose mobile
is on file and who may use the assistant (access level). One WhatsApp conversation per person per day
(`ai_chat_sessions.channel = "whatsapp"`), attached to that day's briefing so "what should I focus on?" works.
"""
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from database import db
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor
from helpers.uae_date import uae_now

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/whatsapp/inbound", tags=["whatsapp-inbound"])

LOG = "whatsapp_inbound_log"
MAX_PER_DAY = 40
MAX_REPLY_CHARS = 1500
INACTIVE_NOTE = "Hi — your Nishka One profile is switched off at the moment, so I can't share company information. Please contact HR to switch it back on."
_TEXT_KEYS = ("text", "body", "message", "msg", "content", "caption")
_FROM_KEYS = ("from", "sender", "mobile", "msisdn", "wa_id", "waId", "phone", "phoneNumber", "phone_number", "source", "customer")
_ID_KEYS = ("id", "messageId", "message_id", "wamid", "msgId", "msg_id")
_NAME_KEYS = ("name", "profileName", "profile_name", "senderName")


def _digits(x: Any) -> str:
    return re.sub(r"\D", "", str(x or ""))


def _text_of(m: Dict[str, Any]) -> str:
    for k in _TEXT_KEYS:
        v = m.get(k)
        if isinstance(v, dict):
            v = v.get("body") or v.get("text") or v.get("content")
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _from_of(m: Dict[str, Any], parent: Optional[Dict[str, Any]] = None) -> str:
    for src in (m, parent or {}):
        for k in _FROM_KEYS:
            v = src.get(k)
            if isinstance(v, dict):
                v = v.get("wa_id") or v.get("waId") or v.get("phone") or v.get("id") or v.get("number")
            if v and len(_digits(v)) >= 8:
                return _digits(v)
    return ""


def extract_inbound_messages(body: Any) -> List[Dict[str, Any]]:
    """→ [{from, text, id, name}] for every inbound TEXT message in a provider callback (statuses are ignored)."""
    out: List[Dict[str, Any]] = []
    if not isinstance(body, dict):
        return out

    def _add(m: Dict[str, Any], parent: Optional[Dict[str, Any]] = None, contacts: Optional[List[Dict[str, Any]]] = None):
        if str(m.get("type") or "text").lower() not in ("text", "chat", "message", "button", "interactive"):
            return
        if m.get("status") and not _text_of(m):
            return  # a delivery receipt, not a message
        text = _text_of(m)
        if not text and isinstance(m.get("button"), dict):
            text = str(m["button"].get("text") or "")
        if not text and isinstance(m.get("interactive"), dict):
            br = m["interactive"].get("button_reply") or m["interactive"].get("list_reply") or {}
            text = str(br.get("title") or "")
        frm = _from_of(m, parent)
        if not text or not frm:
            return
        name = ""
        for c in contacts or []:
            if _digits(c.get("wa_id")) == frm:
                name = str((c.get("profile") or {}).get("name") or "")
        for k in _NAME_KEYS:
            name = name or str(m.get(k) or "")
        mid = next((str(m[k]) for k in _ID_KEYS if m.get(k)), "")
        out.append({"from": frm, "text": text[:2000], "id": mid, "name": name[:80]})

    for ent in body.get("entry") or []:                      # Meta Cloud / most BSPs
        for ch in ent.get("changes") or []:
            val = ch.get("value") or {}
            for m in val.get("messages") or []:
                if isinstance(m, dict):
                    _add(m, val, val.get("contacts"))
    if out:
        return out
    for key in ("messages", "data", "results", "events", "payload"):
        lst = body.get(key)
        if isinstance(lst, dict):
            lst = [lst]
        if isinstance(lst, list):
            for m in lst:
                if isinstance(m, dict):
                    _add(m, body)
    if out:
        return out
    if _text_of(body) and _from_of(body) and not body.get("status"):   # flat single message
        _add(body)
    return out


# ── sender → employee ────────────────────────────────────────────────
async def find_employee_by_phone(phone: str) -> Optional[Dict[str, Any]]:
    """Active profiles first; pt.530 — a switched-off profile is still recognised (whatsapp_gate decides what it gets)."""
    want = _digits(phone)
    if len(want) < 8:
        return None
    tail = want[-9:]
    rx = {"$regex": r"\D*".join(tail) + r"\D*$"}  # digits may be stored with spaces / dashes / 0 prefix
    q = {"$or": [{"official_mobile": rx}, {"personal_mobile": rx}, {"mobile_number": rx}, {"whatsapp_number": rx}]}
    cands = [u async for u in db.users.find(q, {"_id": 0, "password": 0, "password_hash": 0}).limit(10)]
    cands.sort(key=lambda u: u.get("is_active") is False)
    for u in cands:
        for f in ("official_mobile", "personal_mobile", "mobile_number", "whatsapp_number"):
            if _digits(u.get(f)).endswith(tail):
                return u
    return None


_ACKS = {"ok", "okay", "k", "kk", "thanks", "thank you", "thankyou", "thx", "ty", "tq", "noted", "great", "good", "fine", "done", "got it", "sure",
         "cool", "nice", "super", "perfect", "welcome", "yes", "no", "hmm", "hi", "hello", "hey", "good morning", "good evening", "gm"}


def _is_ack(text: str) -> bool:
    """Acknowledgements ('ok', 'thanks', a thumbs-up) get no Claude reply."""
    t = re.sub(r"[^\w\s]", "", (text or "").lower()).strip()
    t = re.sub(r"\s+", " ", t)
    return len(re.sub(r"[^\w]", "", t)) < 3 or t in _ACKS


def _for_whatsapp(text: str) -> str:
    t = re.sub(r"^#{1,6}\s*", "", text or "", flags=re.M)
    t = re.sub(r"\*\*(.+?)\*\*", r"*\1*", t)
    t = re.sub(r"(?m)^\s*[-•]\s+", "• ", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t if len(t) <= MAX_REPLY_CHARS else t[:MAX_REPLY_CHARS - 1].rstrip() + "…"


async def _send_reply(phone: str, text: str, employee_id: str) -> Dict[str, Any]:
    """Inside the 24-h window a plain session text is allowed (Nexus /v1/whatsapp/text); otherwise the template path."""
    ctx = {"module": "routes.whatsapp_inbound", "kind": "ai_whatsapp_reply", "employee_id": employee_id}
    try:
        from routes.whatsapp_nexus import get_nexus_config, nexus_active, send_text
        cfg = await get_nexus_config()
        if nexus_active(cfg):
            res = await send_text(phone, text, config=cfg)
            if res.get("success") or res.get("suppressed"):
                try:
                    from routes.whatsapp_delivery import log_send
                    await log_send(phone, text, res, "routes.whatsapp_inbound", ctx)
                except Exception:  # noqa: BLE001
                    pass
                return res
            logger.info("[wa-inbound] Nexus session text failed (%s) — using the template path", res.get("error"))
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] Nexus text path error: %s", e)
    from routes.whatsapp_service import send_whatsapp_text
    return await send_whatsapp_text(phone, text, context=ctx)


async def _whatsapp_session(u: Dict[str, Any], today: str) -> Dict[str, Any]:
    from routes.ai_assistant import SESS
    s = await db[SESS].find_one({"employee_id": u["employee_id"], "channel": "whatsapp", "date": today, "deleted": {"$ne": True}}, {"_id": 0})
    if s:
        return s
    ctx = None
    try:
        from routes.ai_briefing import COL, _scopes_for
        scopes = _scopes_for(u)
        if scopes:
            b = await db[COL].find_one({"scope": {"$in": scopes}, "dry_run": {"$ne": True}}, {"_id": 0, "briefing_id": 1, "title": 1}, sort=[("created_at", -1)])
            if b:
                ctx = {"kind": "briefing", "ref": b["briefing_id"], "title": b.get("title") or "Morning briefing"}
    except Exception as e:  # noqa: BLE001
        logger.info("[wa-inbound] briefing context skipped: %s", e)
    now = datetime.now(timezone.utc).isoformat()
    import uuid
    s = {"session_id": f"chat-{uuid.uuid4().hex[:12]}", "employee_id": u["employee_id"], "title": f"WhatsApp · {datetime.strptime(today, '%Y-%m-%d').strftime('%d/%m/%Y')}",
         "created_at": now, "updated_at": now, "message_count": 0, "channel": "whatsapp", "date": today, **({"context": ctx} if ctx else {})}
    await db[SESS].insert_one(dict(s))
    return s


async def handle_inbound_text(phone: str, text: str, *, msg_id: str = "", provider: str = "webhook", name: str = "", send: bool = True) -> Dict[str, Any]:
    """Resolve the sender → ask Claude → reply. Always returns what happened (also written to whatsapp_inbound_log)."""
    now = datetime.now(timezone.utc).isoformat()
    today = uae_now().date().isoformat()
    digits = _digits(phone)
    rec: Dict[str, Any] = {"phone_masked": (digits[:5] + "…" + digits[-3:]) if len(digits) > 8 else digits, "phone_tail": digits[-4:], "text": text[:500], "msg_id": msg_id,
                           "provider": provider, "name": name, "created_at": now, "date": today}
    if msg_id and await db[LOG].find_one({"msg_id": msg_id, "provider": provider}, {"_id": 1}):
        return {"ok": True, "duplicate": True}
    u = await find_employee_by_phone(digits)
    if not u:
        rec.update(outcome="unknown_number")
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": "unknown_number"}
    rec.update(employee_id=u["employee_id"], employee_name=u.get("name") or "")
    from routes.ai_assistant import whatsapp_gate
    gate = await whatsapp_gate(u)
    if gate.get("inactive"):
        rec["inactive_profile"] = True
    if not gate.get("allowed"):
        reply = (INACTIVE_NOTE if gate.get("reason") == "inactive_note" else
                 "Hi — Nishka AI replies are available to management only at the moment. Please use the Nishka One app for your questions.")
        outcome = "inactive_note" if gate.get("reason") == "inactive_note" else "not_allowed"
        rec.update(outcome=outcome, reply=reply)
        res = await _send_reply(digits, reply, u["employee_id"]) if send else {"skipped": True}
        rec["sent"] = bool(res.get("success"))
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": outcome, "reply": reply, "send": res}
    clean = text.strip()
    from helpers import wa_remind  # pt.531 — "remind" → nudge whoever holds the listed tickets / requests (no Claude call)
    if wa_remind.is_remind(clean):
        reply = await wa_remind.handle(u, clean, bool(gate.get("management")) and gate.get("intents") is None)
        rec.update(outcome="remind", reply=reply[:1500])
        res = await _send_reply(digits, reply, u["employee_id"]) if send else {"skipped": True}
        rec["sent"] = bool(res.get("success"))
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": "remind", "employee_id": u["employee_id"], "reply": reply, "send": res}
    if _is_ack(clean):
        rec.update(outcome="ignored_short")
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": "ignored_short"}
    used = await db[LOG].count_documents({"employee_id": u["employee_id"], "date": today, "outcome": "answered"})
    if used >= MAX_PER_DAY:
        reply = f"You have reached today's limit of {MAX_PER_DAY} WhatsApp questions — please continue in the Nishka One app."
        rec.update(outcome="rate_limited", reply=reply)
        res = await _send_reply(digits, reply, u["employee_id"]) if send else {"skipped": True}
        await db[LOG].insert_one(dict(rec))
        return {"ok": True, "outcome": "rate_limited", "reply": reply, "send": res}
    s = await _whatsapp_session(u, today)
    from routes.ai_assistant import answer_for_user
    try:
        ans = await answer_for_user({**u, "_channel": "whatsapp"}, s["session_id"], clean, gate.get("intents"), gate.get("note") or "")
    except HTTPException as e:
        ans = {"answer": f"Sorry — {e.detail}", "intent": "error", "error": str(e.detail)}
    except Exception as e:  # noqa: BLE001
        logger.exception("[wa-inbound] answer failed: %s", e)
        ans = {"answer": "Sorry — the assistant is busy, please ask again in a moment.", "intent": "error", "error": str(e)[:200]}
    reply = _for_whatsapp(ans.get("answer") or "")
    try:
        await wa_remind.remember(u["employee_id"], ans.get("data") or {})
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] could not keep the listed items: %s", e)
    res = await _send_reply(digits, reply, u["employee_id"]) if send else {"skipped": True}
    rec.update(outcome="answered" if not ans.get("error") else "answer_error", reply=reply[:1500], intent=ans.get("intent"), session_id=s["session_id"],
               sent=bool(res.get("success")), suppressed=bool(res.get("suppressed")), send_error=res.get("error") or res.get("reason"))
    await db[LOG].insert_one(dict(rec))
    return {"ok": True, "outcome": rec["outcome"], "employee_id": u["employee_id"], "intent": ans.get("intent"), "reply": reply, "session_id": s["session_id"], "send": res}


async def process_webhook_inbound(body: Any, provider: str) -> int:
    """Called by the delivery webhook (after statuses) — one background task per inbound text."""
    msgs = extract_inbound_messages(body)
    import asyncio
    for m in msgs:
        asyncio.create_task(handle_inbound_text(m["from"], m["text"], msg_id=m.get("id") or "", provider=provider, name=m.get("name") or ""))
    return len(msgs)


# ── admin ────────────────────────────────────────────────────────────
async def _superadmin(request: Request) -> Dict[str, Any]:
    me = current_actor(request)
    u = await db.users.find_one({"employee_id": str(me.get("employee_id") or "")}, {"_id": 0, "employee_id": 1, "role": 1})
    if not u or not is_full_access(u["employee_id"], str(u.get("role") or "")):
        raise HTTPException(status_code=403, detail="SuperAdmin only")
    return u


@router.get("/log")
async def inbound_log(request: Request, limit: int = Query(20, ge=1, le=200)):
    await _superadmin(request)
    rows = [r async for r in db[LOG].find({}, {"_id": 0}).sort("created_at", -1).limit(limit)]
    return {"rows": rows, "today": await db[LOG].count_documents({"date": uae_now().date().isoformat()})}


class Simulate(BaseModel):
    phone: str
    text: str
    send: bool = False


@router.post("/simulate")
async def simulate(body: Simulate, request: Request):
    """SuperAdmin tester: run an inbound WhatsApp question as if it arrived from `phone`; send=false returns the reply only."""
    await _superadmin(request)
    return await handle_inbound_text(body.phone, body.text, msg_id="", provider="simulate", send=body.send)
