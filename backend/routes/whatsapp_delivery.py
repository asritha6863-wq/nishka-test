# ruff: noqa: E501
"""pt.317 — WhatsApp delivery check.

Every WhatsApp attempt is logged in `whatsapp_send_log` (chokepoint: whatsapp_service.send_whatsapp_text). This module pairs
those sends with the provider's delivery / read receipts (`whatsapp_delivery_receipts`, fed by the Engati/ConnectPanels
status webhook) and serves:
  GET /api/whatsapp/delivery/board   — IT team board: ticks per message, flagged numbers, whether receipts are flowing
  GET /api/whatsapp/delivery/for     — the sends behind one ticket / purchase request (ticket page, PR page)
"""
import logging
import os
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/whatsapp/delivery", tags=["whatsapp-delivery"])

SEND_LOG = "whatsapp_send_log"
BOARD_IDS = {"007", "107"}           # pt.294 — leaders who may see WhatsApp delivery status (+ SuperAdmin role, + IT dept)
AWAIT_AFTER_H = 2                    # connected but no receipt after this → "awaiting"
SOURCE_LABELS = {
    "routes.procurement_alerts": "Procurement", "routes.procurement_setup": "Procurement", "routes.ticket_setup": "Helpdesk", "routes.tickets": "Helpdesk",
    "routes.sales_report_scheduler": "Daily Sales", "routes.walk_in_summary": "Walk-ins", "routes.walk_ins": "Walk-ins", "routes.staff_reminders": "Staff reminders",
    "routes.doc_expiry_scheduler": "Document expiry", "routes.morning_brief_scheduler": "Morning brief", "routes.overstock_alerts_scheduler": "Overstock",
    "routes.weekly_radar_scheduler": "Weekly radar", "routes.otp_auth": "Login OTP", "routes.notification_center": "Notifications", "routes.notifications": "Notifications",
    "routes.excel_upload": "Uploads", "helpers.security_alerts": "Security", "helpers.roster_sanity": "Roster", "routes.whatsapp_engati": "Test send",
}
_SECRET_SOURCES = ("routes.otp_auth",)   # never store the text of login codes


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _norm(phone) -> str:
    from routes.whatsapp_engati import _norm_wa_phone
    return _norm_wa_phone(phone)


def _mask(phone: str) -> str:
    p = str(phone or "")
    return p if len(p) <= 5 else p[:4] + "•" * (len(p) - 7) + p[-3:]


def source_label(src: str) -> str:
    if src in SOURCE_LABELS:
        return SOURCE_LABELS[src]
    tail = (src or "").rsplit(".", 1)[-1].replace("_scheduler", "").replace("_", " ").strip()
    return tail.title() or "Other"


async def log_send(phone: str, text: str, res: Dict[str, Any], caller: str, ctx: Dict[str, Any]) -> None:
    ph = _norm(phone)
    if not ph:
        return
    src = str(ctx.get("module") or caller or "")
    msg = "(login code — not stored)" if src in _SECRET_SOURCES else str(text or "")[:220]
    await db[SEND_LOG].insert_one({
        "log_id": str(uuid.uuid4()), "phone": ph, "phone_masked": _mask(ph), "message": msg, "sent_at": _now().isoformat(),
        "success": bool(res.get("success")), "suppressed": bool(res.get("suppressed")), "error": None if res.get("success") else (res.get("error") or res.get("reason")),
        "provider": res.get("provider") or ("engati" if res.get("message_id") == "engati" else None), "source": src, "label": source_label(src),
        "kind": ctx.get("kind"), "employee_id": str(ctx["employee_id"]) if ctx.get("employee_id") else None,
        "pr_id": ctx.get("pr_id"), "ticket_id": ctx.get("ticket_id"),
    })


# ───────────────────────────── pairing sends with receipts ─────────────────────────────
async def receipts_connected() -> Dict[str, Any]:
    from routes.whatsapp_engati import real_receipts_count, last_real_receipt_at
    n = await real_receipts_count(30)
    return {"connected": n > 0, "receipts_30d": n, "last_receipt_at": await last_real_receipt_at()}


async def _phone_index(phones: List[str]) -> Dict[str, dict]:
    """+9715… → {employee_id, name} from the staff register (official / work / personal mobile, many formats)."""
    from helpers.email_settings import normalize_phone_intl
    out: Dict[str, dict] = {}
    want = set(phones)
    async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "mobile": 1, "department": 1}):
        for raw in (u.get("official_mobile"), u.get("mobile_number"), u.get("personal_mobile"), u.get("mobile")):
            if not raw:
                continue
            ph = _norm(normalize_phone_intl(raw) or raw)
            if ph in want and ph not in out:
                out[ph] = {"employee_id": u.get("employee_id"), "name": u.get("name"), "department": u.get("department")}
    return out


def _best(receipts: List[dict]) -> Optional[dict]:
    """Same rule as whatsapp_engati.latest_status_for_phone: a confirmed delivery/read wins; only then failed; else highest rank."""
    if not receipts:
        return None
    success = [r for r in receipts if r.get("rank", 0) >= 2]
    if success:
        return sorted(success, key=lambda r: (r.get("rank", 0), r.get("status_at") or ""))[-1]
    failed = [r for r in receipts if r.get("rank", 0) < 0]
    if failed:
        return sorted(failed, key=lambda r: r.get("status_at") or "")[-1]
    return sorted(receipts, key=lambda r: (r.get("rank", 0), r.get("status_at") or ""))[-1]


async def ticks_for(rows: List[dict], connected: bool) -> List[dict]:
    """Attach `tick` (read · delivered · sent · awaiting · failed · undelivered · rejected · suppressed) to each send-log row.
    A receipt belongs to the LAST send to that phone before it arrived (receipts carry no message id from the broadcast API)."""
    if not rows:
        return []
    from routes.whatsapp_engati import DELIVERY_RECEIPTS_COLLECTION
    phones = sorted({r["phone"] for r in rows})
    since = min(r["sent_at"] for r in rows)
    recs: Dict[str, List[dict]] = {}
    async for d in db[DELIVERY_RECEIPTS_COLLECTION].find({"phone": {"$in": phones}, "test": {"$ne": True}, "received_at": {"$gte": since}}, {"_id": 0}):
        recs.setdefault(d["phone"], []).append(d)
    by_phone: Dict[str, List[dict]] = {}
    for r in rows:
        by_phone.setdefault(r["phone"], []).append(r)
    now_iso = _now().isoformat()
    cutoff = (_now() - timedelta(hours=AWAIT_AFTER_H)).isoformat()
    for ph, sends in by_phone.items():
        sends.sort(key=lambda r: r["sent_at"])
        for i, s in enumerate(sends):
            nxt = sends[i + 1]["sent_at"] if i + 1 < len(sends) else now_iso
            if s.get("suppressed"):
                s["tick"], s["tick_at"] = "suppressed", None
                continue
            if not s.get("success"):
                s["tick"], s["tick_at"] = "failed", s["sent_at"]
                continue
            win = [d for d in recs.get(ph, []) if s["sent_at"] <= (d.get("received_at") or "") < nxt and d.get("source") != "seed"]
            best = _best(win)
            if best:
                s["tick"], s["tick_at"], s["tick_error"] = best["status"], best.get("status_at"), best.get("error")
            elif connected and s["sent_at"] < cutoff:
                s["tick"], s["tick_at"] = "awaiting", None
            else:
                s["tick"], s["tick_at"] = "sent", s["sent_at"]
    return rows


def _decorate(rows: List[dict], idx: Dict[str, dict]) -> None:
    for r in rows:
        who = idx.get(r["phone"]) or {}
        r["name"] = who.get("name") or r.get("name") or "(unknown number)"
        r["employee_id"] = r.get("employee_id") or who.get("employee_id")
        r["department"] = who.get("department")
        r.pop("phone", None)


BAD = ("failed", "undelivered", "rejected", "awaiting")


async def _can_see(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    eid = str(actor.get("employee_id") or "")
    me = await db.users.find_one({"employee_id": eid}, {"_id": 0, "department": 1, "name": 1, "role": 1}) or {}
    dept = str(me.get("department") or actor.get("department") or "").upper()
    ok = (actor.get("role") or me.get("role") or "").lower() == "superadmin" or eid in BOARD_IDS or dept.startswith("IT")
    if not ok:
        raise HTTPException(status_code=403, detail="WhatsApp delivery status is for the IT team and leadership")
    actor["department"] = dept
    return actor


def _connection_block(conn: Dict[str, Any]) -> Dict[str, Any]:
    from routes.whatsapp_engati import CONNECTPANELS_SETUP_STEPS
    return {**conn, "hint": None if conn["connected"] else
            "Delivery / read receipts are not flowing yet: ConnectPanels (Engati) has not posted any status callback to Nishka One. "
            "Until the webhook URL (portal → Email Settings → Daily Sales → Check recipients) is pasted into ConnectPanels, every successful send shows a single ✓ 'sent'.",
            "setup_steps": None if conn["connected"] else CONNECTPANELS_SETUP_STEPS}


@router.get("/board")
async def board(request: Request, days: int = 7, source: str = "", q: str = "", limit: int = 300):
    await _can_see(request)
    days = max(1, min(int(days or 7), 30))
    since = (_now() - timedelta(days=days)).isoformat()
    flt: Dict[str, Any] = {"sent_at": {"$gte": since}}
    if source:
        flt["label"] = source
    rows = await db[SEND_LOG].find(flt, {"_id": 0}).sort("sent_at", -1).to_list(max(50, min(int(limit or 300), 1000)))
    conn = await receipts_connected()
    rows = await ticks_for(rows, conn["connected"])
    idx = await _phone_index([r["phone"] for r in rows])
    # flagged numbers: judged on the LATEST send per phone inside the window
    latest: Dict[str, dict] = {}
    per_phone: Dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: r["sent_at"]):
        latest[r["phone"]] = r
        pp = per_phone.setdefault(r["phone"], {"sends": 0, "fails": 0, "reached": 0})
        pp["sends"] += 1
        pp["fails"] += 1 if r["tick"] in ("failed", "undelivered", "rejected") else 0
        pp["reached"] += 1 if r["tick"] in ("delivered", "read") else 0
    flagged = []
    for ph, r in latest.items():
        if r["tick"] in BAD:
            who = idx.get(ph) or {}
            flagged.append({"phone_masked": r["phone_masked"], "name": who.get("name") or "(unknown number)", "employee_id": r.get("employee_id") or who.get("employee_id"),
                            "department": who.get("department"), "tick": r["tick"], "error": r.get("error") or r.get("tick_error"), "last_at": r["sent_at"], "label": r.get("label"),
                            **per_phone[ph]})
    flagged.sort(key=lambda f: (f["tick"] == "awaiting", -(f["fails"]), f["last_at"]))
    _decorate(rows, idx)
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in (r.get("name") or "").lower() or ql in (r.get("employee_id") or "").lower() or ql in (r.get("message") or "").lower() or ql in (r.get("label") or "").lower()]
    summary = {k: 0 for k in ("total", "read", "delivered", "sent", "awaiting", "failed", "suppressed")}
    for r in rows:
        summary["total"] += 1
        t = r["tick"]
        summary["failed" if t in ("failed", "undelivered", "rejected") else t] += 1
    labels = sorted({r.get("label") or "Other" for r in rows})
    return {"days": days, "since": since, "connection": _connection_block(conn), "summary": summary, "flagged": flagged, "rows": rows, "labels": labels,
            "safety_mode": os.environ.get("SAFETY_MODE", "false").lower() in ("true", "1", "yes")}


@router.get("/for")
async def sends_for(request: Request, ref_type: str, ref_id: str):
    """Sends behind one ticket / purchase request. Ticket: IT team / assignee / requester / board viewers. PR: board viewers + procurement caps."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    eid = str(actor.get("employee_id") or "")
    allowed = False
    try:
        await _can_see(request)
        allowed = True
    except HTTPException:
        pass
    if ref_type == "ticket":
        t = await db.tickets.find_one({"ticket_id": ref_id}, {"_id": 0, "created_by": 1, "assigned_to": 1})
        if not t:
            raise HTTPException(status_code=404, detail="Ticket not found")
        allowed = allowed or eid in (t.get("created_by"), t.get("assigned_to"))
        flt = {"ticket_id": ref_id}
    elif ref_type == "pr":
        pr = await db.proc_requisitions.find_one({"pr_id": ref_id}, {"_id": 0, "requested_by.employee_id": 1})
        if not pr:
            raise HTTPException(status_code=404, detail="Request not found")
        allowed = allowed or (pr.get("requested_by") or {}).get("employee_id") == eid
        flt = {"pr_id": ref_id}
    else:
        raise HTTPException(status_code=400, detail="ref_type must be ticket or pr")
    if not allowed:
        raise HTTPException(status_code=403, detail="Not allowed to see the alerts for this record")
    rows = await db[SEND_LOG].find(flt, {"_id": 0}).sort("sent_at", -1).to_list(100)
    conn = await receipts_connected()
    rows = await ticks_for(rows, conn["connected"])
    _decorate(rows, await _phone_index([r["phone"] for r in rows]) if rows else {})
    return {"connection": _connection_block(conn), "rows": rows}


async def ticks_by_employee(pr_id: str) -> Dict[str, List[dict]]:
    """PR page: employee_id → [{sent_at, tick}] for the sends logged against this request (newest first)."""
    rows = await db[SEND_LOG].find({"pr_id": pr_id}, {"_id": 0}).sort("sent_at", -1).to_list(200)
    if not rows:
        return {}
    conn = await receipts_connected()
    rows = await ticks_for(rows, conn["connected"])
    out: Dict[str, List[dict]] = {}
    for r in rows:
        if r.get("employee_id"):
            out.setdefault(r["employee_id"], []).append({"sent_at": r["sent_at"], "tick": r["tick"], "tick_at": r.get("tick_at"), "error": r.get("error") or r.get("tick_error"), "kind": r.get("kind")})
    return out
