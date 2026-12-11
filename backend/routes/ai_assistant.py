"""pt.460 — Nishka AI assistant (Claude Sonnet 5.5) + plain-English upload summaries.

Chat: persistent sessions (ai_chat_sessions / ai_chat_messages), every turn = classify → OUR aggregation → answer,
so numbers are never invented. Reuses the Ask-Nishka intents (sales, walk-ins, incentives, performers, staff) and adds
scheme_customers, sop_policy and general. Follow-up questions work because the classifier and the writer both see the
last turns of the conversation. Answers stream over SSE (portal) or come back as JSON (phone app).
Access: SuperAdmin always; the setting `settings{setting_type:"ai_assistant"}.access` widens it to management/HO or everyone.
"""
import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from database import db
from helpers.ai_models import TEXT_MODEL, TEXT_MODEL_LABEL, llm_key, text_chat
from helpers.branch_scope import normalize_branch, get_user_allowed_branches
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor
from helpers.uae_date import uae_now

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ai", tags=["AI assistant"])

SESS, MSGS, SUMMARIES = "ai_chat_sessions", "ai_chat_messages", "upload_ai_summaries"
MANAGEMENT_ROLES = {"superadmin", "coo", "chairman", "md", "director", "cluster_director", "zonal_director", "hr", "admin",
                    "manager", "store_manager", "area_manager", "ho", "head_office", "finance", "accounts", "it"}
ACCESS_LEVELS = ("admins", "management", "everyone")
WA_ACCESS = ("management", "everyone")          # pt.530 — who may message the assistant on WhatsApp
INACTIVE_MODES = ("full", "sales_only", "note")  # pt.530 — a switched-off profile messaging on WhatsApp
REPLY_LANGS = ("english", "same", "both")              # pt.640 — the language of a WhatsApp answer (English and Malayalam questions are understood either way)
VOICE_REPLIES = ("off", "voice_note", "listen_link")   # pt.640 — the WhatsApp answer also spoken: a voice note, or a link that plays it
_ML = "Malayalam (Malayalam script, or Malayalam typed in English letters)"
_KEEP = "Keep names, store names, ticket / request numbers, AED amounts and every figure exactly as in DATA."
LANG_RULES = {
    "english": f"- LANGUAGE: the question may be in English or in {_ML}. Understand it either way and ALWAYS write the whole answer in English only — never in Malayalam.",
    "same": f"- LANGUAGE: answer in the language of the question — a question in {_ML} gets the whole answer in Malayalam, written in Malayalam script; an English question gets English. {_KEEP}",
    "both": f"- LANGUAGE: the question may be in English or in {_ML}. ALWAYS answer in two parts, whatever the language of the question: the full answer in English first, then a line with only ———, then the same answer in Malayalam (Malayalam script). {_KEEP}",
}
LANG_ASK = {   # the last line of the request — the rule again, where it weighs most
    "english": "Write the answer in ENGLISH only (no Malayalam), even when the question is in Malayalam.",
    "same": "Write the answer in the language of the new question: Malayalam (also when typed in English letters) → Malayalam script; English → English.",
    "both": "Write the answer twice: in English, then a line with only ———, then the same in Malayalam script — both parts, also for an English question.",
}
_HAS_ML = re.compile(r"[\u0D00-\u0D7F]")
_REWRITE = {
    "english": "Rewrite the message in English only. Keep every figure, name, store name, ticket / request number, AED amount and the order of the lines exactly as they are. Output only the rewritten message.",
    "both": "Translate the message into Malayalam (Malayalam script). Keep every figure, name, store name, ticket / request number and AED amount exactly as it is, and keep the line breaks. Output only the translation.",
}


async def _in_language(answer: str, lang: str, session_id: str) -> str:
    """pt.640 — the safety net behind the language rule: an 'Always English' answer that still carries Malayalam is rewritten in English;
    an 'English + Malayalam' answer that came in English only gets its Malayalam half. One extra call, only when the rule was not followed."""
    wrong = (lang == "english" and _HAS_ML.search(answer)) or (lang == "both" and not _HAS_ML.search(answer))
    if not wrong or not answer:
        return answer
    try:
        from emergentintegrations.llm.chat import UserMessage
        fixed = (await text_chat(f"{session_id}-lang-{uuid.uuid4().hex[:8]}", _REWRITE[lang]).send_message(UserMessage(text=answer)) or "").strip()
    except Exception as e:  # noqa: BLE001
        logger.warning("[ai-assistant] language rewrite failed: %s", e)
        return answer
    if lang == "english":
        return fixed if fixed and not _HAS_ML.search(fixed) else answer
    return f"{answer}\n\n———\n\n{fixed}" if _HAS_ML.search(fixed) else answer
DEFAULT_FEATURED = "Spark of Diwali"
SALES_INTENTS = {"sales_turnover", "daily_sales", "today_sales_report", "general", "unknown"}
STAFF_WA_INTENTS = {"helpdesk_tickets", "procurement_status", "sop_policy", "general", "unknown"}
HISTORY_TURNS = 8


# ── access ───────────────────────────────────────────────────────────
async def access_setting() -> Dict[str, Any]:
    s = await db.settings.find_one({"setting_type": "ai_assistant"}, {"_id": 0}) or {}
    return {"enabled": s.get("enabled", True), "access": s.get("access") if s.get("access") in ACCESS_LEVELS else "admins",
            "briefing_enabled": s.get("briefing_enabled", True), "updated_at": s.get("updated_at"), "updated_by": s.get("updated_by"),
            "whatsapp_access": s.get("whatsapp_access") if s.get("whatsapp_access") in WA_ACCESS else "management",
            "inactive_mode": s.get("inactive_mode") if s.get("inactive_mode") in INACTIVE_MODES else "full",
            "featured_collection": s.get("featured_collection", DEFAULT_FEATURED) or "",
            "reply_language": s.get("reply_language") if s.get("reply_language") in REPLY_LANGS else "english",
            "voice_reply": s.get("voice_reply") if s.get("voice_reply") in VOICE_REPLIES else "off"}


def _is_management(u: Dict[str, Any]) -> bool:
    role = str(u.get("role") or "").strip().lower()
    return bool(u.get("is_admin")) or role in MANAGEMENT_ROLES or str(u.get("branch_id") or "").upper() in ("HO", "HEAD OFFICE")


async def _user(request: Request) -> Dict[str, Any]:
    me = current_actor(request)
    eid = str(me.get("employee_id") or "")
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "branch_id": 1, "branch": 1, "is_active": 1, "designation": 1})
    if not u or u.get("is_active") is False:
        raise HTTPException(status_code=401, detail="Please sign in again")
    return u


async def can_use(u: Dict[str, Any]) -> Dict[str, Any]:
    st = await access_setting()
    full = is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or ""))
    if not st["enabled"] and not full:
        return {"allowed": False, "reason": "The AI assistant is switched off for now", "access": st["access"], "can_manage": full}
    ok = full or st["access"] == "everyone" or (st["access"] == "management" and _is_management(u))
    return {"allowed": ok, "access": st["access"], "can_manage": full, "model": TEXT_MODEL_LABEL,
            "whatsapp_access": st["whatsapp_access"], "inactive_mode": st["inactive_mode"], "featured_collection": st["featured_collection"],
            "reply_language": st["reply_language"], "voice_reply": st["voice_reply"],
            "reason": None if ok else {"admins": "Only SuperAdmins can use the assistant while it is being tested",
                                       "management": "The assistant is open to management and head office only"}.get(st["access"], "Not allowed")}


async def whatsapp_gate(u: Dict[str, Any]) -> Dict[str, Any]:
    """pt.530 — WhatsApp: management as in the app; every staff member when whatsapp_access = everyone (sales stay management-only);
    a switched-off profile follows inactive_mode (full / sales_only / note)."""
    st = await access_setting()
    full = is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or ""))
    mgmt = full or _is_management(u)
    inactive = u.get("is_active") is False
    base = await can_use(u)
    if inactive and st["inactive_mode"] == "note":
        return {"allowed": False, "inactive": True, "reason": "inactive_note"}
    if not st["enabled"] and not full:
        return {"allowed": False, "inactive": inactive, "reason": base.get("reason")}
    allowed = base["allowed"] or (st["whatsapp_access"] == "everyone")
    intents, note = None, ""
    if not mgmt:
        intents = set(STAFF_WA_INTENTS)
        note = "On WhatsApp, sales and store figures are shared with management only. I can help with your helpdesk tickets, procurement requests and HR policies."
    if inactive and st["inactive_mode"] == "sales_only":
        intents = (intents or set(SALES_INTENTS)) & SALES_INTENTS
        note = "Your Nishka One profile is switched off, so on WhatsApp I can only share sales figures. Please contact HR to switch it back on."
    return {"allowed": allowed, "inactive": inactive, "management": mgmt, "intents": intents, "note": note, "reason": base.get("reason")}


async def _gate(request: Request) -> Dict[str, Any]:
    u = await _user(request)
    acc = await can_use(u)
    if not acc["allowed"]:
        raise HTTPException(status_code=403, detail=acc["reason"] or "Not allowed")
    if not llm_key():
        raise HTTPException(status_code=503, detail="AI assistant is not configured (missing LLM key)")
    return u


@router.get("/assistant/access")
async def assistant_access(request: Request):
    u = await _user(request)
    return await can_use(u)


class AccessUpdate(BaseModel):
    access: Optional[str] = None
    enabled: Optional[bool] = None
    briefing_enabled: Optional[bool] = None
    whatsapp_access: Optional[str] = None
    inactive_mode: Optional[str] = None
    featured_collection: Optional[str] = None
    reply_language: Optional[str] = None
    voice_reply: Optional[str] = None


@router.put("/assistant/access")
async def assistant_set_access(body: AccessUpdate, request: Request):
    u = await _user(request)
    if not is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or "")):
        raise HTTPException(status_code=403, detail="Only SuperAdmin can change who may use the assistant")
    patch: Dict[str, Any] = {}
    if body.access is not None:
        if body.access not in ACCESS_LEVELS:
            raise HTTPException(status_code=400, detail=f"access must be one of {ACCESS_LEVELS}")
        patch["access"] = body.access
    if body.enabled is not None:
        patch["enabled"] = bool(body.enabled)
    if body.briefing_enabled is not None:
        patch["briefing_enabled"] = bool(body.briefing_enabled)
    if body.whatsapp_access is not None:
        if body.whatsapp_access not in WA_ACCESS:
            raise HTTPException(status_code=400, detail=f"whatsapp_access must be one of {WA_ACCESS}")
        patch["whatsapp_access"] = body.whatsapp_access
    if body.inactive_mode is not None:
        if body.inactive_mode not in INACTIVE_MODES:
            raise HTTPException(status_code=400, detail=f"inactive_mode must be one of {INACTIVE_MODES}")
        patch["inactive_mode"] = body.inactive_mode
    if body.reply_language is not None:
        if body.reply_language not in REPLY_LANGS:
            raise HTTPException(status_code=400, detail=f"reply_language must be one of {REPLY_LANGS}")
        patch["reply_language"] = body.reply_language
    if body.voice_reply is not None:
        if body.voice_reply not in VOICE_REPLIES:
            raise HTTPException(status_code=400, detail=f"voice_reply must be one of {VOICE_REPLIES}")
        patch["voice_reply"] = body.voice_reply
    if body.featured_collection is not None:
        if not body.featured_collection.strip():
            raise HTTPException(status_code=400, detail="Type the collection name to show with 'today's sale' (e.g. Spark of Diwali)")
        patch["featured_collection"] = body.featured_collection.strip()[:60]
    if not patch:
        raise HTTPException(status_code=400, detail="Nothing to change")
    patch.update({"setting_type": "ai_assistant", "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": u["employee_id"]})
    await db.settings.update_one({"setting_type": "ai_assistant"}, {"$set": patch}, upsert=True)
    try:
        from helpers.audit import log_audit
        await log_audit(employee_id=u["employee_id"], action="ai_assistant_access", details=f"AI assistant: {', '.join(f'{k}={v}' for k, v in patch.items() if k not in ('setting_type', 'updated_at', 'updated_by'))}")
    except Exception:  # noqa: BLE001
        pass
    return await access_setting()


# ── sessions ─────────────────────────────────────────────────────────
def _sess_view(s: Dict[str, Any]) -> Dict[str, Any]:
    return {k: s.get(k) for k in ("session_id", "title", "created_at", "updated_at", "message_count", "last_intent", "context")}


@router.get("/assistant/sessions")
async def list_sessions(request: Request):
    u = await _gate(request)
    rows = [_sess_view(s) async for s in db[SESS].find({"employee_id": u["employee_id"], "deleted": {"$ne": True}}, {"_id": 0}).sort("updated_at", -1).limit(40)]
    return {"rows": rows}


class SessionContext(BaseModel):
    kind: str  # upload kind (scheme_report / stock_turn …) or "briefing"
    ref: str


class NewSession(BaseModel):
    title: Optional[str] = None
    context: Optional[SessionContext] = None


async def _load_context(ctx: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The document a context session talks about: an upload's stats + AI note, or a morning briefing."""
    if not ctx:
        return None
    if ctx.get("kind") == "briefing":
        d = await db["ai_briefings"].find_one({"briefing_id": ctx.get("ref")}, {"_id": 0, "data": 1, "text": 1, "date": 1, "scope": 1, "title": 1})
        return {"type": "morning_briefing", **d} if d else None
    d = await db[SUMMARIES].find_one({"kind": ctx.get("kind"), "ref": ctx.get("ref")}, {"_id": 0, "kind": 1, "ref": 1, "title": 1, "stats": 1, "summary": 1, "created_at": 1})
    return {"type": "uploaded_report", **d} if d else None


@router.post("/assistant/sessions")
async def new_session(body: NewSession, request: Request):
    u = await _gate(request)
    now = datetime.now(timezone.utc).isoformat()
    ctx = body.context.model_dump() if body.context else None
    if ctx:
        doc = await _load_context(ctx)
        if not doc:
            raise HTTPException(status_code=404, detail="That report / briefing was not found")
        ctx["title"] = (body.title or doc.get("title") or ctx["kind"])[:80]
    s = {"session_id": f"chat-{uuid.uuid4().hex[:12]}", "employee_id": u["employee_id"], "title": (body.title or (ctx or {}).get("title") or "New conversation")[:80],
         "created_at": now, "updated_at": now, "message_count": 0, **({"context": ctx} if ctx else {})}
    await db[SESS].insert_one(dict(s))
    return _sess_view(s)


@router.delete("/assistant/sessions/{session_id}")
async def delete_session(session_id: str, request: Request):
    u = await _gate(request)
    r = await db[SESS].update_one({"session_id": session_id, "employee_id": u["employee_id"]}, {"$set": {"deleted": True}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"ok": True}


@router.get("/assistant/sessions/{session_id}/messages")
async def session_messages(session_id: str, request: Request):
    u = await _gate(request)
    s = await db[SESS].find_one({"session_id": session_id, "employee_id": u["employee_id"], "deleted": {"$ne": True}}, {"_id": 0})
    if not s:
        raise HTTPException(status_code=404, detail="Conversation not found")
    rows = [m async for m in db[MSGS].find({"session_id": session_id}, {"_id": 0, "message_id": 1, "role": 1, "content": 1, "intent": 1, "created_at": 1, "error": 1}).sort("created_at", 1).limit(200)]
    return {"session": _sess_view(s), "rows": rows}


# ── grounding (our own data) ─────────────────────────────────────────
async def _scope(u: Dict[str, Any]):
    full = is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or ""))
    allowed = None if full else await get_user_allowed_branches(db, str(u.get("employee_id") or ""))
    return None if allowed is None else {normalize_branch(b) for b in allowed}


async def _scheme_customers(spec: Dict[str, Any], allowed, now) -> Dict[str, Any]:
    """Scheme book for the asker's stores: open states, overdue money, Direct (no salesperson) and the month's new-scheme leaders."""
    from routes.scheme_payouts import COL, OPEN_STATES, STATE_LABEL
    from routes.scheme_crm import ensure_crm_fresh
    await ensure_crm_fresh()
    match: Dict[str, Any] = {"source": "pos_report"}
    branch = normalize_branch(spec.get("branch") or "") if spec.get("branch") else None
    if branch:
        match["store_branch"] = branch
    elif allowed is not None:
        match["store_branch"] = {"$in": sorted(allowed)}
    st = {"$ifNull": ["$crm.state", "active"]}
    by_state: Dict[str, int] = {}
    async for g in db[COL].aggregate([{"$match": match}, {"$group": {"_id": st, "n": {"$sum": 1}, "due": {"$sum": {"$ifNull": ["$crm.amount_due", 0]}}}}]):
        by_state[g["_id"]] = {"count": g["n"], "amount_due": round(g["due"], 2)}
    direct = await db[COL].count_documents({**match, "employee_id": {"$in": [None, ""]}, "employee_name": {"$in": [None, ""]}})
    month = spec.get("month") if isinstance(spec.get("month"), int) and 1 <= spec.get("month") <= 12 else now.month
    year = spec.get("year") if isinstance(spec.get("year"), int) and 2000 < spec.get("year") < 2100 else now.year
    ym = f"{year:04d}-{month:02d}"
    leaders = []
    async for g in db[COL].aggregate([{"$match": {**match, "invoice_date": {"$gte": f"{ym}-01", "$lte": f"{ym}-31"}}},
                                      {"$group": {"_id": {"id": {"$ifNull": ["$employee_id", ""]}, "name": {"$ifNull": ["$employee_name", ""]}}, "n": {"$sum": 1},
                                                  "value": {"$sum": {"$ifNull": ["$total_scheme_value", 0]}}, "branches": {"$addToSet": "$store_branch"}}},
                                      {"$sort": {"n": -1, "value": -1}}, {"$limit": 8}]):
        leaders.append({"seller": g["_id"]["name"] or "Direct — no salesperson", "seller_id": g["_id"]["id"], "new_schemes": g["n"], "scheme_value": round(g["value"], 2), "branches": g["branches"]})
    by_branch = []
    async for g in db[COL].aggregate([{"$match": {**match, "$expr": {"$in": [st, OPEN_STATES]}}}, {"$group": {"_id": "$store_branch", "open": {"$sum": 1},
                                      "overdue": {"$sum": {"$cond": [{"$in": [st, ["overdue", "lapsed"]]}, 1, 0]}}, "due": {"$sum": {"$ifNull": ["$crm.amount_due", 0]}}}}, {"$sort": {"overdue": -1}}]):
        by_branch.append({"branch": g["_id"], "open": g["open"], "overdue": g["overdue"], "amount_due": round(g["due"], 2)})
    return {"intent": "scheme_customers", "branch": branch or "all your stores", "states": {STATE_LABEL.get(k, k): v for k, v in by_state.items()},
            "open_total": sum(v["count"] for k, v in by_state.items() if k in OPEN_STATES), "direct_no_salesperson": direct,
            "by_branch": by_branch[:15], "month": ym, "new_scheme_leaders": leaders,
            "note": "Direct = POS invoice saved without a salesperson; a store manager can assign one in Scheme Customers."}


async def _sop_policy(question: str, u: Dict[str, Any]) -> Dict[str, Any]:
    from routes.sop_knowledge_base import search_kb
    try:
        res = await search_kb(q=question, employee_id=u["employee_id"], department=None, limit=4)
    except HTTPException as e:
        return {"intent": "sop_policy", "error": str(e.detail)}
    docs = []
    for r in res.get("results") or []:
        steps = [f"{i + 1}. {s.get('action') or ''} — {s.get('detail') or ''}".strip(" —") for i, s in enumerate(r.get("steps") or [])][:12]
        docs.append({"code": r.get("id") or r.get("code"), "title": r.get("title"), "department": r.get("department"), "category": r.get("category"),
                     "description": (r.get("description") or "")[:600], "steps": steps, "version": r.get("version")})
    return {"intent": "sop_policy", "matches": docs, "note": "Answer only from these SOPs; if none fits say the policy is not documented and suggest who to ask (HR / department head)."}


async def _stock_turn(spec: Dict[str, Any], u: Dict[str, Any], allowed, now) -> Dict[str, Any]:
    """pt.469 — stock turn (sales ÷ average stock) per store › category › product type › karat, same engine and
    RBAC as the Stock Turn page. Default window = last 3 months; type filter via filters.product_type."""
    from datetime import timedelta as _td
    from helpers.ai_periods import resolve_period
    from helpers.ai_sales_turnover import SEGMENTS, resolve_product_type
    from routes.sales_dashboard.stock_turn import _ptype_label, stock_turn_value_report
    today = now.date()
    if spec.get("date_from") or spec.get("month") or (spec.get("period") or "").lower() == "year" or spec.get("year"):
        df, dt, label, _kind = resolve_period(spec, now)
    else:
        df, dt, label = (today - _td(days=90)).isoformat(), today.isoformat(), "last 3 months"
    floor = (today - _td(days=730)).isoformat()
    if df < floor:
        df = floor
        label += " (clipped to the last 24 months)"
    branch = normalize_branch(spec["branch"]) if spec.get("branch") else None
    aset = {normalize_branch(b) for b in allowed} if allowed is not None else None
    if branch and aset is not None and branch not in aset:
        return {"intent": "stock_turn", "error": f"{branch} is outside your branch scope."}
    filters = spec.get("filters") if isinstance(spec.get("filters"), dict) else {}
    want_type = resolve_product_type(filters.get("product_type") or filters.get("product") or "")
    seg = (spec.get("segment") or "").strip().lower().replace(" ", "_") or None
    want_codes = set(SEGMENTS.get(seg, [])) if seg else set()
    cat_text = (filters.get("category") or "").strip().upper()
    try:
        rep = await stock_turn_value_report(employee_id=u["employee_id"], from_date=df, to_date=dt, branch=branch)
    except HTTPException as e:
        return {"intent": "stock_turn", "error": str(e.detail)}
    rows: List[Dict[str, Any]] = []

    def _sold(x):
        return f"{round(float(x.get('sale_metric') or 0), 1)} {x.get('unit') or ''}".strip()

    def _row(b, c, x, level, karats=None):
        r = {"branch": b["branch"], "category": c["category"], "level": level, "turn": x.get("turn"), "target": x.get("target"), "gap_pct": x.get("gap_pct"),
             "health": x.get("health"), "sold": _sold(x), "avg_stock": f"{round(float(x.get('avg_stock') or 0), 1)} {x.get('unit') or ''}".strip(),
             "has_stock": x.get("has_stock"), "days": x.get("snapshot_days")}
        if level == "category" and x.get("current_stock") is not None:  # pt.491 — "stock details" questions
            r["current_stock"] = f"{round(float(x.get('current_stock') or 0), 1)} {x.get('unit') or ''}".strip()
            r["stock_as_of"] = ((x.get("series") or [{}])[-1] or {}).get("date")
        if level == "product_type":
            r["product_type"] = x.get("label")
        if karats:
            r["karats"] = [{"karat": k.get("karat"), "turn": k.get("turn"), "target": k.get("target"), "gap_pct": k.get("gap_pct"), "sold": _sold(k)} for k in karats if k.get("has_stock") or k.get("has_sales")]
        if level == "category" and x.get("dead_stock"):
            r["dead_stock"] = True
        return r

    for b in rep.get("branches") or []:
        for c in b.get("categories") or []:
            if want_codes and c.get("code") not in want_codes:
                continue
            if cat_text and cat_text not in (c.get("category") or "").upper() and cat_text != c.get("code"):
                continue
            if want_type:
                for t in c.get("types") or []:
                    if t.get("type") == want_type and (t.get("has_stock") or t.get("has_sales")):
                        rows.append(_row(b, c, t, "product_type", t.get("karats")))
            else:
                r = _row(b, c, c, "category")
                slow = sorted([t for t in (c.get("types") or []) if t.get("has_stock") and t.get("turn") is not None], key=lambda t: t["turn"])
                r["slowest_types"] = [{"product_type": t["label"], "turn": t["turn"], "target": t.get("target"), "gap_pct": t.get("gap_pct"), "sold": _sold(t)} for t in slow[:5]]
                r["fastest_types"] = [{"product_type": t["label"], "turn": t["turn"], "sold": _sold(t)} for t in slow[-3:][::-1]]
                rows.append(r)
    out = {"intent": "stock_turn", "period": label, "date_from": df, "date_to": dt, "branch": branch or ("your stores" if aset is not None else "all stores"),
           "product_type": _ptype_label(want_type) if want_type else None, "rows": rows[:40], "thresholds": rep.get("health_thresholds"),
           "definitions": {"turn": "sales in the period ÷ average stock held (weight basis in grams for gold; value basis for studded) — annualise mentally, do not recompute",
                           "target": "turn goal from Turn Goals (null = no goal set)", "gap_pct": "% above (+) or below (−) the target", "health": "green / amber / red against the turn thresholds",
                           "dead_stock": "items unsold beyond the old-stock age"}}
    if not rows:
        out["note"] = "No stock-turn rows for that store / category / product type in the period (stock snapshots may be missing)."
    if filters.get("product_type") and not want_type:
        out["note"] = f"'{filters.get('product_type')}' is not a known product type; known types: Chain, Bangle, Ring, Earring, Pendant, Necklace, Bracelet, Set, Chain Pendant, Anklet, Coin / Bar …"
    return out


async def _run(intent: str, spec: Dict[str, Any], u: Dict[str, Any], allowed, question: str) -> Dict[str, Any]:
    now = uae_now()
    if intent == "scheme_customers":
        return await _scheme_customers(spec, allowed, now)
    if intent == "sop_policy":
        return await _sop_policy(question, u)
    if intent == "stock_value":  # pt.534 — management only; others get the stock by category (grams / AED) instead
        from helpers.ai_stock_value import sees_stock_value, stock_value_data, wa_sees_stock_value
        try:
            sees = await wa_sees_stock_value(u) if u.get("_channel") == "whatsapp" else sees_stock_value(u)   # pt.548 — WhatsApp: management list only
            if sees:
                return await stock_value_data(spec, allowed, now)
            out = await _stock_turn(spec, u, allowed, now)
            out["note"] = "The AED value of the company's stock is shared with management (Chairman, MD, COO, directors) only — here is the stock by category."
            return out
        except Exception as e:  # noqa: BLE001
            logger.exception("[ai-assistant] stock_value failed: %s", e)
            return {"intent": "stock_value", "error": "Could not work out the stock value just now — please ask again in a moment."}
    if intent == "stock_turn":
        try:
            return await _stock_turn(spec, u, allowed, now)
        except Exception as e:  # noqa: BLE001
            logger.error("[ai-assistant] stock_turn failed: %s", e)
            return {"intent": "stock_turn", "error": "Could not compute the stock turn just now."}
    if intent in ("duty_roster", "scheme_collection"):  # pt.491
        from helpers.ai_store_ops import duty_roster_data, scheme_collection_data
        return await (duty_roster_data if intent == "duty_roster" else scheme_collection_data)(spec, allowed, now)
    if intent in ("helpdesk_tickets", "procurement_status", "today_sales_report"):  # pt.530
        from helpers import ai_ops_status as ops
        try:
            if intent == "helpdesk_tickets":
                return await ops.tickets_data(spec, u, question)
            if intent == "procurement_status":
                return await ops.procurement_data(spec, u, question)
            if not (is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or "")) or _is_management(u)):
                return {"intent": intent, "error": "The daily sales report is shared with management only."}
            return await ops.today_sales_report(spec, now, allowed, (await access_setting())["featured_collection"])
        except Exception as e:  # noqa: BLE001
            logger.exception("[ai-assistant] %s failed: %s", intent, e)
            return {"intent": intent, "error": "Could not fetch that just now — please ask again in a moment."}
    if intent == "general":
        return {"intent": "general", "note": "No business data needed unless an attached_document is present — answer from general knowledge about Nishka One (an HR + sales portal for Nishka Jewellery) and be brief."}
    from routes.ai_search import _run_intent
    month = spec.get("month") if isinstance(spec.get("month"), int) and 1 <= spec.get("month") <= 12 else now.month
    year = spec.get("year") if isinstance(spec.get("year"), int) and 2000 < spec.get("year") < 2100 else now.year
    return await _run_intent(intent, spec, year, month, now, allowed, requester=u)


# ── prompts ──────────────────────────────────────────────────────────
def _classify_sys() -> str:
    from routes.ai_search import _CLASSIFY_SYS
    base = _CLASSIFY_SYS.replace('"employee_lookup","unknown"]', '"employee_lookup","scheme_customers","scheme_collection","sop_policy","stock_turn","stock_value","duty_roster","today_sales_report","helpdesk_tickets","procurement_status","general","unknown"]')
    return base + """
Additional intents:
- "today_sales_report": the plain daily sales question — "what is the sale for today", "today's sale", "today sales report", "sales today", "how much did we sell today", "today's sales report" — when NO product / segment / category / collection / purity / supplier / salesperson / breakdown / GP-only / comparison is asked. Fill branch when one store is named. (Sales are uploaded the next morning, so this report shows yesterday's full sales plus the featured collection.) Any other sales question stays "sales_turnover".
- "helpdesk_tickets": helpdesk / IT / maintenance / workshop / support tickets — pending or open tickets, a ticket's status, "my tickets", "what happened to my laptop complaint", a ticket number (TKT-…), overdue / SLA-breached / escalated tickets. Fill branch when a store is named; employee "me" when the asker means their own tickets.
- "procurement_status": procurement / purchase requests / requisitions (PR-…) / purchase orders (PO-…) — which stage a request is at, who it is waiting on, pending approvals, "where is my request", "what is pending in procurement", "requests waiting for me". Fill branch when a store is named; employee "me" when the asker means their own requests.
- "scheme_customers": anything about scheme / instalment customers — how many are overdue or due, overdue amount, Direct (no salesperson) schemes, who opened the most schemes this month / the scheme leader, a store's scheme book. Fill branch / month / year when named.
- "scheme_collection": scheme / instalment COLLECTION for a month — how much was collected vs due, collection %, unpaid instalments, "scheme collection this month / last month", "my collection" / "collection sales" when NO product collection is named (a named jewellery collection such as "Spark of Diwali" is sales_turnover). Fill branch / month / year when named.
- "duty_roster": who is on duty / working today (or tomorrow / a date → date_ref), how many staff are on the morning or evening shift, who is off or on leave, the store's duty roster. Fill branch when named.
- "stock_value": the VALUE / worth / total of the stock — "what is my current stock value", "total stock value", "how much is our stock worth", "what is my total stock (of the company / store)", "gold stock value", "studded stock value", "company stock in AED / millions". Fill branch when one store is named. Fill purity when a karat is named ("22K stock value" → purity "22K"; "18K diamond stock" → purity "18K", segment "diamond") and segment when a category is named ("diamond stock in Barsha" → segment "diamond", branch Barsha; "coins and bars stock value" → "coins"; "gold jewellery stock" → "gold_jewellery"; "studded stock" → "studded"; "platinum stock" → "platinum"). A plain "<karat or category> stock (in <store>)" with no turn / grams / product type asked is stock_value. Fill compare when the change over time is asked ("how much did the stock value change", "stock value vs last week", "stock trend this month vs last month" → "last_week" / "last_month"; leave null otherwise — last week is shown anyway).
- Other stock questions ("stock details by category", "current / closing stock of bangles", "gold grams per karat in Karama") are "stock_turn" — its rows carry current_stock.
- "sop_policy": HR policies, SOPs, procedures, rules ("what is the leave policy", "how do I process a sales return", "dress code", "probation rules").
- "stock_turn": stock turn / turnover ratio / how fast stock moves / slow or dead stock / turn vs target — for a store, a category (gold jewellery, diamond, coins → segment) or a PRODUCT TYPE ("stock turn for bangles in Karama" → branch Karama, filters {"product_type":"BANGLE"}). Period: date_from/date_to or month when stated, else leave null (last 3 months is assumed). Sales of a product type (how much / how many bangles SOLD) is sales_turnover, not stock_turn.
- "general": greetings, thanks, what can you do, explanations that need no company data. ALSO use "general" when the conversation has an ATTACHED DOCUMENT (an uploaded report's figures or a morning briefing) and the question is about that document itself ("why did overdue grow?", "which store should I focus on?", "explain the third bullet") — the document is always supplied as DATA.
Product questions (all sales_turnover): "how many Spark of Diwali pieces did Karama sell" → branch Karama, filters {"collection":"Spark of Diwali"} (add group_by "branch" for "per store"); "Karama bangle vs necklace sales last 6 months" → branch Karama, group_by "product_type", date_from/date_to = the last 6 months (add group_by "month" ONLY if a month-wise trend is asked); "how many bangles did Barsha sell in October" → filters {"product_type":"BANGLE"}; "which supplier / sub-brand / purity sold most" → group_by supplier / sub_brand / purity. History is available for the last 24 months.
This is a CONVERSATION: use the earlier turns to resolve follow-ups ("and for Karama?", "same for last month", "who was second?") — carry the branch / period / metric forward from the previous question when the new one does not restate them."""


def _answer_sys() -> str:
    from routes.ai_search import _ANSWER_SYS
    return _ANSWER_SYS + """
- For today_sales_report DATA: give ONLY sale details — no GP, no advice, no extra commentary. First line "Sales for <report_date> (yesterday)" (if a note says it is an older day, say that day instead); then one line per store "STORE — AED turnover_net · N bills · N pcs" (largest first); then "Total — AED … · N bills · N pcs"; then the featured_collection block: "<name> — <report_date>: AED … · N pcs" (per-store lines when day_by_store has more than one store) and "Till date (since till_date_from): AED … · N pcs". If featured_collection.day has no sales say "no <name> sales that day". Keep it under 15 lines.
- For helpdesk_tickets DATA: open with open_total and the by_status counts in one line (mention sla_breached when > 0); then one line per row "TKT-… · STORE · title — status · with NAME · N days" (oldest first, max 12, flag ⚠ SLA breached / 🚨 emergency). For ticket_detail give the full status in 3–5 lines. Mention when only the asker's own tickets are shown.
- For procurement_status DATA: open with open_total, the by_stage counts and waiting_on_you when > 0; then one line per row "PR-… · STORE · items — stage (waiting on NAMES) · N days at this stage" (max 12, flag rows waiting_on_you); for request_detail give the stage, who it waits on, PO / supplier when present.
- When DATA has an "error" for these intents, give it as one polite line and nothing else.
- For scheme_customers DATA: open with open_total and the overdue count / amount_due, mention direct_no_salesperson when > 0 (one line), then the new_scheme_leaders for "month" as "1. SELLER — N new schemes · AED value", and by_branch lines when more than one store. Use the note when relevant.
- For scheme_collection DATA: per store one line "STORE — collected AED paid_aed of due_aed (rate_pct%) · paid_n of due_n instalments · unpaid unpaid_n (AED unpaid_aed) · new_n new schemes", then the total when more than one store; say the month label and report_as_of once; mention the running-month note when present.
- For duty_roster DATA: per store "STORE — on duty N: morning X · evening Y · full day Z · off W · leave L", then the names per shift when the user asks who (or when the store has 12 or fewer staff on duty); for a store with published false give its note. Say the date once.
- For stock_value DATA: reply with "lines" EXACTLY as given (same numbers, same order, one per line; keep the "×" calculation line and the "vs last week / last month" trend lines) — never add, round or recompute anything yourself and never add a line that is not in "lines" (e.g. no "By store" block for one store). Drop the "By store" block only when the user asked for the total only; when they only ask how much it changed you may give just the first line, the Total line, the "vs …" lines and By store. Then add rate_note / assumed_note / stale_note / weight_note / purity_note / trend_note when present (one short line each). Under 24 lines.
- For stock_turn rows with current_stock: when the user asks about stock, give current_stock (with unit, as of stock_as_of) per category first, then the turn. When DATA has a note about the AED value being for management only, say it in one line first.
- For sop_policy DATA: answer from "matches" only, cite the SOP title (and code) you used, give the steps as a short numbered list when the question is "how do I…"; if matches is empty say it is not documented in the SOP library and whom to ask.
- For stock_turn DATA: one line per row "STORE · Category › Product type — turn X vs target Y (gap %, health) · sold S · avg stock A" (omit target/gap when null; say "no target set"), karats as a short indented list when present; for category rows mention the slowest_types (and dead_stock when true). Quote the period once. Never recompute a turn.
- For sales_turnover DATA with group_by "product_type": the keys are product types (Bangle, Necklace …); give pieces and turnover for each; when the user compared two types, answer the comparison directly first. Mention history_note when present.
- For general DATA: answer briefly and helpfully; you are the Nishka One assistant and can look up sales (by collection, category, product type, supplier, purity …), current stock and stock turn, walk-ins, today's duty roster (morning / evening staff), scheme collection, incentives, scheme customers, staff, SOP policies, open helpdesk tickets and procurement request stages for the asker's stores, up to 24 months back.
- For sales_turnover DATA with today_note: say the figures are for that day (today's sales are uploaded the next morning) in one short line.
- When DATA contains "attached_document" (an uploaded report's stats + note, or a morning briefing with its figures), the user is asking about THAT document: answer from its numbers first, quote the exact figures, and say plainly when the document does not contain what they ask.
- When DATA contains "out_of_scope": the user asked about asked_branch, which is NOT one of their stores. Start with ONE polite line, e.g. "KARAMA isn't one of your stores, so I can't share its figures — here it is for your stores (BARSHA, HAMDAN):", then answer from DATA, which already covers only your_stores. Never give or guess any figure for asked_branch.
- You are talking in a running conversation — keep continuity with earlier turns and never repeat the full context."""


def _history_text(msgs: List[Dict[str, Any]]) -> str:
    if not msgs:
        return "(no earlier turns)"
    return "\n".join(f"{'User' if m['role'] == 'user' else 'Assistant'}: {str(m.get('content') or '')[:700]}" for m in msgs)


def _parse_json(raw: str) -> Dict[str, Any]:
    from routes.ai_search import _parse_json
    return _parse_json(raw)


# ── ask ──────────────────────────────────────────────────────────────
class Ask(BaseModel):
    question: str
    stream: bool = True


async def _prepare(session_id: str, body: Ask, request: Request):
    u = await _gate(request)
    from routes.ai_search import _check_rate
    _check_rate(u["employee_id"])
    return await prepare_for_user(u, session_id, body.question or "")


async def prepare_for_user(u: Dict[str, Any], session_id: str, question: str, allowed_intents: Optional[set] = None, restricted_note: str = ""):
    """Classify → gather branch-scoped data → build the answer prompt. Shared by the app/portal `ask` and the
    WhatsApp reply channel (pt.463), which has already resolved the user from their phone number.
    pt.530 — allowed_intents (WhatsApp staff / switched-off profiles): any other intent answers restricted_note only."""
    from routes.ai_search import _active_branches
    q = (question or "").strip()
    if not q:
        raise HTTPException(status_code=400, detail="Please type a question")
    if len(q) > 2000:
        raise HTTPException(status_code=400, detail="Please keep the question under 2000 characters")
    s = await db[SESS].find_one({"session_id": session_id, "employee_id": u["employee_id"], "deleted": {"$ne": True}}, {"_id": 0})
    if not s:
        raise HTTPException(status_code=404, detail="Conversation not found")
    history = [m async for m in db[MSGS].find({"session_id": session_id, "error": {"$ne": True}}, {"_id": 0, "role": 1, "content": 1}).sort("created_at", -1).limit(HISTORY_TURNS)]
    history.reverse()
    now = uae_now()
    allowed = await _scope(u)
    branches = await _active_branches()
    ctx = (f"Current date: {now.strftime('%d/%m/%Y')} (UAE). Current month={now.month}, year={now.year}. Active branches: {', '.join(branches)}. "
           f"The asker is employee {u['employee_id']} ({u.get('name') or ''}, {u.get('role') or ''}).")
    if u.get("_channel") == "whatsapp":  # pt.640 — a WhatsApp question may be Malayalam: it is classified like the same question in English
        ctx += f" The question may be in English or in {_ML}: work out what is asked and fill every field in English, exactly as for the same question asked in English."
    if allowed is not None:  # pt.491 — directors: the answer covers exactly their stores, never "other branches are missing"
        ctx += f" The asker's stores (all data is limited to these): {', '.join(sorted(allowed)) or 'none'}."
    user_msg_id = uuid.uuid4().hex
    await db[MSGS].insert_one({"message_id": user_msg_id, "session_id": session_id, "employee_id": u["employee_id"], "role": "user", "content": q, "created_at": datetime.now(timezone.utc).isoformat()})
    try:
        from emergentintegrations.llm.chat import UserMessage
        attached_note = f"\nThis conversation has an ATTACHED DOCUMENT: {s['context'].get('kind')} — {s['context'].get('title', '')}." if s.get("context") else ""
        raw = await text_chat(f"{session_id}-classify-{user_msg_id[:8]}", _classify_sys()).send_message(
            UserMessage(text=f"{ctx}{attached_note}\n\nConversation so far:\n{_history_text(history)}\n\nNew question: {q}"))
        spec = _parse_json(raw)
    except Exception as e:  # noqa: BLE001
        logger.error("[ai-assistant] classify failed: %s", e)
        spec = {"intent": "unknown"}
    intent = spec.get("intent") or "unknown"
    out_scope = None
    asked = normalize_branch(str(spec.get("branch") or "")) if spec.get("branch") else None
    if asked and allowed is not None and asked not in allowed:  # pt.492 — another store: one polite line, then the asker's own stores
        out_scope = {"asked_branch": asked, "your_stores": sorted(allowed)}
        spec = {**spec, "branch": None}
    data = await _run(intent, spec, u, allowed, q) if allowed_intents is None or intent in allowed_intents else {"intent": intent, "error": restricted_note or "Not available here."}
    if out_scope:
        data = {**data, "out_of_scope": out_scope}
    attached = await _load_context(s.get("context"))
    if attached:
        data = {**data, "attached_document": attached}
    prompt = (f"{ctx}\n\nConversation so far:\n{_history_text(history)}\n\nNew question: {q}\n\nDATA (JSON):\n{json.dumps(data, default=str)[:60000]}")
    return u, s, q, intent, spec, data, prompt


async def _finish(session_id: str, u: Dict[str, Any], s: Dict[str, Any], q: str, intent: str, spec: Dict[str, Any], answer: str, error: Optional[str] = None) -> Dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    mid = uuid.uuid4().hex
    await db[MSGS].insert_one({"message_id": mid, "session_id": session_id, "employee_id": u["employee_id"], "role": "assistant", "content": answer, "intent": intent,
                               "spec": spec, "created_at": now, **({"error": True} if error else {})})
    patch: Dict[str, Any] = {"updated_at": now, "last_intent": intent}
    if ((s.get("message_count") or 0) == 0 or s.get("title") in (None, "", "New conversation")) and s.get("channel") != "whatsapp":
        patch["title"] = q[:60] + ("…" if len(q) > 60 else "")
    await db[SESS].update_one({"session_id": session_id}, {"$set": patch, "$inc": {"message_count": 2}})
    try:
        await db.ai_search_log.insert_one({"employee_id": u["employee_id"], "session_id": session_id, "query": q, "intent": intent, "spec": spec, "created_at": now, "assistant": True})
    except Exception:  # noqa: BLE001
        pass
    return {"message_id": mid, "answer": answer, "intent": intent, "session_id": session_id, "error": error}


async def answer_for_user(u: Dict[str, Any], session_id: str, question: str, allowed_intents: Optional[set] = None, restricted_note: str = "") -> Dict[str, Any]:
    """Non-streaming answer for a user resolved outside the HTTP session (WhatsApp replies)."""
    from emergentintegrations.llm.chat import UserMessage
    u, s, q, intent, spec, data, prompt = await prepare_for_user(u, session_id, question, allowed_intents, restricted_note)
    lang = (await access_setting())["reply_language"] if u.get("_channel") == "whatsapp" else ""   # pt.640 — the answer's language is a setting on WhatsApp
    chat = text_chat(f"{session_id}-answer-{uuid.uuid4().hex[:8]}", _answer_sys() + ("\n" + LANG_RULES[lang] if lang else ""))
    try:
        answer = (await chat.send_message(UserMessage(text=prompt + ("\n\n" + LANG_ASK[lang] if lang else ""))) or "").strip()
    except Exception as e:  # noqa: BLE001
        logger.error("[ai-assistant] answer failed: %s", e)
        return await _finish(session_id, u, s, q, intent, spec, "Sorry — the assistant is busy, please ask again in a moment.", error=str(e)[:200])
    if lang:
        answer = await _in_language(answer, lang, session_id)
    return {**(await _finish(session_id, u, s, q, intent, spec, answer)), "data": data, "reply_language": lang}


@router.post("/assistant/sessions/{session_id}/ask")
async def ask(session_id: str, body: Ask, request: Request):
    u, s, q, intent, spec, data, prompt = await _prepare(session_id, body, request)
    from emergentintegrations.llm.chat import UserMessage, TextDelta, StreamDone
    chat = text_chat(f"{session_id}-answer-{uuid.uuid4().hex[:8]}", _answer_sys())

    if not body.stream:
        try:
            answer = (await chat.send_message(UserMessage(text=prompt)) or "").strip()
        except Exception as e:  # noqa: BLE001
            logger.error("[ai-assistant] answer failed: %s", e)
            return await _finish(session_id, u, s, q, intent, spec, "Sorry — the assistant is busy, please ask again in a moment.", error=str(e)[:200])
        return {**(await _finish(session_id, u, s, q, intent, spec, answer)), "data": data}

    async def gen():
        yield f"event: meta\ndata: {json.dumps({'intent': intent, 'session_id': session_id})}\n\n"
        parts: List[str] = []
        err = None
        finished = False
        try:
            try:
                async for ev in chat.stream_message(UserMessage(text=prompt)):
                    if isinstance(ev, TextDelta):
                        parts.append(ev.content)
                        yield f"event: delta\ndata: {json.dumps({'t': ev.content})}\n\n"
                    elif isinstance(ev, StreamDone):
                        break
            except Exception as e:  # noqa: BLE001
                logger.error("[ai-assistant] stream failed: %s", e)
                err = str(e)[:200]
                if not parts:
                    parts.append("Sorry — the assistant is busy, please ask again in a moment.")
            done = await _finish(session_id, u, s, q, intent, spec, "".join(parts).strip(), error=err)
            finished = True
            yield f"event: done\ndata: {json.dumps(done)}\n\n"
        finally:
            if not finished:  # pt.530 — page closed mid-answer: keep the question and what was written so far
                t = asyncio.get_event_loop().create_task(_finish(session_id, u, s, q, intent, spec, "".join(parts).strip() or "(answer interrupted — the page was closed)", error="client_disconnected"))
                _BG.add(t)
                t.add_done_callback(_BG.discard)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── plain-English upload summaries ───────────────────────────────────
_SUMMARY_SYS = """You write a short plain-English summary for a jewellery retail head office after a data file was uploaded into Nishka One.
Use ONLY the figures in the DATA. 3–6 bullet points (•), British English, AED amounts with thousands separators, no markdown headings.
Say what changed, what looks good, and what needs attention (unlinked sellers, overdue growth, skipped rows, missing branches) with a concrete next step.
If a figure is missing do not guess — leave it out. Finish with one line starting "Next:" naming the single most useful action."""

_BG: set = set()


async def generate_upload_summary(kind: str, ref: str, stats: Dict[str, Any], *, title: str, actor: str = "") -> Optional[str]:
    """Claude turns an upload's stats into a plain-English note; stored in upload_ai_summaries (one per kind+ref)."""
    if not llm_key():
        return None
    try:
        from emergentintegrations.llm.chat import UserMessage
        slim = {k: v for k, v in (stats or {}).items() if k not in ("file_hash", "_id") and not isinstance(v, (bytes, bytearray))}
        text = await text_chat(f"upload-summary-{kind}-{ref}", _SUMMARY_SYS).send_message(
            UserMessage(text=f"Upload type: {title}\nDATA (JSON):\n{json.dumps(slim, default=str)[:20000]}"))
        summary = (text or "").strip()
    except Exception as e:  # noqa: BLE001
        logger.warning("[ai-summary] %s %s failed: %s", kind, ref, e)
        await db[SUMMARIES].update_one({"kind": kind, "ref": ref}, {"$set": {"kind": kind, "ref": ref, "title": title, "error": str(e)[:200], "created_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
        return None
    await db[SUMMARIES].update_one({"kind": kind, "ref": ref}, {"$set": {"kind": kind, "ref": ref, "title": title, "summary": summary, "model": TEXT_MODEL[1],
                                                                        "stats": json.loads(json.dumps(stats, default=str)), "by": actor,
                                                                        "created_at": datetime.now(timezone.utc).isoformat()}, "$unset": {"error": ""}}, upsert=True)
    return summary


def schedule_upload_summary(kind: str, ref: str, stats: Dict[str, Any], *, title: str, actor: str = "") -> None:
    """Fire-and-forget (the upload response must not wait for the LLM)."""
    try:
        t = asyncio.get_event_loop().create_task(generate_upload_summary(kind, ref, stats, title=title, actor=actor))
        _BG.add(t)
        t.add_done_callback(_BG.discard)
    except Exception as e:  # noqa: BLE001
        logger.info("[ai-summary] not scheduled: %s", e)


@router.get("/upload-summary")
async def upload_summary(request: Request, kind: str, ref: str):
    u = await _user(request)
    if not (is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or "")) or _is_management(u)):
        raise HTTPException(status_code=403, detail="Upload summaries are for management and head office")
    d = await db[SUMMARIES].find_one({"kind": kind, "ref": ref}, {"_id": 0})
    if not d:
        return {"ready": False, "kind": kind, "ref": ref}
    return {"ready": bool(d.get("summary")), **d}


class SummaryReq(BaseModel):
    kind: str
    ref: str
    title: Optional[str] = None
    stats: Dict[str, Any]


@router.post("/upload-summary")
async def upload_summary_generate(body: SummaryReq, request: Request):
    """Regenerate (or create) the note for an upload from its stats — synchronous, used by the 'Explain this upload' button."""
    u = await _gate(request)
    s = await generate_upload_summary(body.kind, body.ref, body.stats, title=body.title or body.kind, actor=u["employee_id"])
    if not s:
        raise HTTPException(status_code=502, detail="The AI could not write the summary just now")
    return {"ready": True, "kind": body.kind, "ref": body.ref, "summary": s}
