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
from pydantic import BaseModel

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/whatsapp/delivery", tags=["whatsapp-delivery"])

SEND_LOG = "whatsapp_send_log"
BOARD_IDS = {"007"}                  # pt.516 — WhatsApp delivery status: 007 + the SuperAdmin role ONLY
AWAIT_AFTER_H = 2                    # connected but no receipt after this → "awaiting"
SOURCE_LABELS = {
    "routes.procurement_alerts": "Procurement", "routes.procurement_setup": "Procurement", "routes.ticket_setup": "Helpdesk", "routes.tickets": "Helpdesk",
    "routes.sales_report_scheduler": "Daily Sales", "routes.walk_in_summary": "Walk-ins", "routes.walk_ins": "Walk-ins", "routes.staff_reminders": "Staff reminders",
    "routes.doc_expiry_scheduler": "Document expiry", "routes.morning_brief_scheduler": "Morning brief", "routes.overstock_alerts_scheduler": "Overstock",
    "routes.weekly_radar_scheduler": "Weekly radar", "routes.otp_auth": "Login OTP", "routes.notification_center": "Notifications", "routes.notifications": "Notifications",
    "routes.excel_upload": "Uploads", "helpers.security_alerts": "Security", "helpers.roster_sanity": "Roster", "routes.whatsapp_engati": "Test send",
    "routes.whatsapp_delivery": "Delivery digest",
}
DIGEST_HOUR_UAE = 10                 # pt.318 — daily flagged-numbers digest to IT (+ 007/107)
DIGEST_DAYS = 7
DIGEST_LOG = "whatsapp_digest_log"
UAE = timedelta(hours=4)
_SECRET_SOURCES = ("routes.otp_auth", "routes.account_unlock", "routes.portal_login", "routes.signin_security")   # never store the text of login / unlock codes and one-tap unlock links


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


NO_CREDIT_TEXT = "WhatsApp credit has run out, please top up"


def is_no_credit(err: Any) -> bool:
    """pt.633 — the provider refused the message because its prepaid credit is used up (e& Nexus: ERROR_INSUFFICIENT_BALANCE)."""
    low = str(err or "").lower()
    return "insufficient" in low and any(t in low for t in ("balance", "credit", "fund"))


async def log_send(phone: str, text: str, res: Dict[str, Any], caller: str, ctx: Dict[str, Any]) -> None:
    ph = _norm(phone)
    if not ph:
        return
    src = str(ctx.get("module") or caller or "")
    msg = "(login code — not stored)" if src in _SECRET_SOURCES else str(text or "")[:220]
    extra: Dict[str, Any] = {"resend_of": ctx["resend_of"]} if ctx.get("resend_of") else {}
    if not res.get("success") and not res.get("suppressed") and is_no_credit(res.get("error")):   # pt.633 — refused for no credit: the whole text is kept so it can be sent again
        extra["no_credit"] = True
        if src not in _SECRET_SOURCES:
            extra["full_text"] = str(text or "")
    await db[SEND_LOG].insert_one({
        **extra,
        "log_id": str(uuid.uuid4()), "phone": ph, "phone_masked": _mask(ph), "message": msg, "sent_at": _now().isoformat(),
        "success": bool(res.get("success")), "suppressed": bool(res.get("suppressed")), "error": None if res.get("success") else (res.get("error") or res.get("reason")),
        "provider": res.get("provider") or ("engati" if res.get("message_id") == "engati" else None), "source": src,
        "nexus_error": (res.get("nexus_error") or None) if not res.get("suppressed") else None,
        "label": "Profit warnings" if str(ctx.get("kind") or "").startswith("gp_flags") else source_label(src),
        "kind": ctx.get("kind"), "employee_id": str(ctx["employee_id"]) if ctx.get("employee_id") else None,
        "pr_id": ctx.get("pr_id"), "ticket_id": ctx.get("ticket_id"),
        "by": str(ctx["by"]) if ctx.get("by") else None, "invoice_number": ctx.get("invoice_number"), "contact_id": ctx.get("contact_id"),  # pt.491 — per-customer history
        "retry_id": ctx.get("retry_id"), "attempt": ctx.get("attempt"), "will_retry": bool(ctx.get("will_retry")),  # pt.532 — provider-outage retries
    })


def plain_reason(err: Any) -> str:
    """pt.532 — why a message did not arrive, in plain English (WhatsApp + e-mail)."""
    e = str(err or "").strip()
    low = e.lower()
    if not e:
        return "Not delivered"
    if is_no_credit(e):
        return NO_CREDIT_TEXT
    if "msisdn" in low or "length" in low or ("invalid" in low and ("number" in low or "phone" in low or "recipient" in low)):
        return "Mobile number on the profile looks wrong (country code / length) — please correct it"
    if "muted" in low:
        return "The person switched these WhatsApp alerts off"
    if any(t in low for t in ("502", "503", "504", "bad gateway", "service unavailable", "gateway timeout", "timed out", "timeout", "temporarily", "connection")):
        return "WhatsApp service was down for a moment"
    if "429" in low or "too many" in low or "rate limit" in low:
        return "Too many messages at once — WhatsApp asked us to slow down"
    if "token" in low or "credential" in low or "unauthori" in low or "401" in low:
        return "WhatsApp provider login has expired — IT must renew the key"
    if "template" in low:
        return "The WhatsApp message template is not available — IT must check it"
    if "authentication failed" in low or "smtp auth" in low:
        return "E-mail mailbox login failed — IT must check the mailbox password"
    if "not configured" in low or "not set up" in low:
        return "Sending is not set up on the server"
    if "safety_mode" in low or "suppressed" in low:
        return "Not sent from the preview server (test copy only)"
    if low in ("failed", "undelivered", "rejected", "awaiting"):
        return {"failed": "WhatsApp could not deliver it", "undelivered": "WhatsApp says not delivered (number not on WhatsApp or phone off)",
                "rejected": "WhatsApp rejected the message", "awaiting": "No delivery receipt yet"}[low]
    if "no mobile" in low:
        return "No mobile number on the profile"
    if "no email" in low or "no e-mail" in low:
        return "No e-mail address on the profile"
    return e[:160]


# ───────────────────────────── pairing sends with receipts ─────────────────────────────
async def receipts_connected() -> Dict[str, Any]:
    from routes.whatsapp_engati import real_receipts_count, last_real_receipt_at
    n = await real_receipts_count(30)
    return {"connected": n > 0, "receipts_30d": n, "last_receipt_at": await last_real_receipt_at()}


async def _phone_index(phones: List[str], eids: Optional[List[str]] = None) -> Dict[str, dict]:
    """+9715… → {employee_id, name} from the staff register (official / work / personal mobile, many formats); "#<eid>" keys when the log carries an employee id."""
    from helpers.email_settings import normalize_phone_intl
    out: Dict[str, dict] = {}
    want = set(phones)
    want_eids = {str(e) for e in (eids or []) if e}
    async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "mobile": 1, "department": 1, "nationality": 1}):
        if str(u.get("employee_id") or "") in want_eids:
            out["#" + str(u["employee_id"])] = {"employee_id": u.get("employee_id"), "name": u.get("name"), "department": u.get("department")}
        for raw in (u.get("official_mobile"), u.get("mobile_number"), u.get("personal_mobile"), u.get("mobile")):
            if not raw:
                continue
            ph = _norm(normalize_phone_intl(raw, nationality=u.get("nationality")) or raw)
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
        who = idx.get(r["phone"]) or idx.get("#" + str(r.get("employee_id") or "")) or {}
        r["name"] = who.get("name") or r.get("name") or "(unknown number)"
        r["employee_id"] = r.get("employee_id") or who.get("employee_id")
        r["department"] = who.get("department")
        if r.get("tick") in ("failed", "undelivered", "rejected"):
            r["reason"] = plain_reason(r.get("tick_error") or r.get("error") or r["tick"])   # pt.633 — plain words, never the provider's code
        r.pop("phone", None)
        r.pop("full_text", None)


BAD = ("failed", "undelivered", "rejected", "awaiting")


def can_see_delivery(actor: Optional[dict]) -> bool:
    """pt.516 — the only people who may see WhatsApp sent / delivered / read status: 007 and the SuperAdmin role."""
    a = actor or {}
    return str(a.get("employee_id") or "") in BOARD_IDS or str(a.get("role") or "").lower() == "superadmin"


async def _can_see(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not can_see_delivery(actor):
        raise HTTPException(status_code=403, detail="WhatsApp delivery status is only for 007 and Super Admin")
    return actor


async def _connection_block(conn: Dict[str, Any], actor: Optional[dict] = None) -> Dict[str, Any]:
    """pt.318 — carries the exact webhook URL (token included) for WhatsApp administrators so IT can paste it into ConnectPanels."""
    from routes.whatsapp_engati import CONNECTPANELS_SETUP_STEPS, webhook_public_url, get_engati_config, _engati_can_edit
    out = {**conn, "hint": None if conn["connected"] else
           "Delivery / read receipts are not flowing yet: ConnectPanels (Engati) has not posted any status callback to Nishka One. "
           "Until the status-webhook URL below is pasted into ConnectPanels, every successful send shows a single ✓ 'sent'.",
           "setup_steps": None if conn["connected"] else CONNECTPANELS_SETUP_STEPS, "webhook_url": None, "webhook_admin": False}
    if actor and not conn["connected"]:
        eid = str(actor.get("employee_id") or "")
        try:
            if await _engati_can_edit(eid):
                cfg = await get_engati_config() or {}
                out["webhook_admin"] = True
                out["webhook_url"] = webhook_public_url(cfg.get("webhook_token") or "") or None
                out["webhook_url_hint"] = ("Copy this exact URL (keep the ?token=… part) into ConnectPanels → Configure → Deployment → WhatsApp → Status Webhook."
                                           if out["webhook_url"] else "PUBLIC_BASE_URL is not set on the server — the webhook URL cannot be built yet.")
            else:
                out["webhook_url_hint"] = "The URL carries a secret token — ask a WhatsApp administrator (SuperAdmin / 007) to copy it from this board or from the portal (Email Settings → Daily Sales → Check recipients)."
        except Exception as e:  # noqa: BLE001
            logger.warning("[wa-delivery] webhook url: %s", e)
    return out


def _flagged(rows: List[dict], idx: Dict[str, dict]) -> List[dict]:
    """Numbers whose LATEST send inside the window failed / was undelivered / is still awaiting a receipt (rows must carry `phone` + `tick`)."""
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
            who = idx.get(ph) or idx.get("#" + str(r.get("employee_id") or "")) or {}
            flagged.append({"phone_masked": r["phone_masked"], "name": who.get("name") or "(unknown number)", "employee_id": r.get("employee_id") or who.get("employee_id"),
                            "department": who.get("department"), "tick": r["tick"], "error": r.get("error") or r.get("tick_error"), "last_at": r["sent_at"], "label": r.get("label"),
                            "reason": plain_reason(r.get("error") or r.get("tick_error") or r["tick"]),
                            **per_phone[ph]})
    flagged.sort(key=lambda f: (f["tick"] == "awaiting", -(f["fails"]), f["last_at"]))
    return flagged


@router.get("/board")
async def board(request: Request, days: int = 7, source: str = "", q: str = "", limit: int = 300):
    actor = await _can_see(request)
    days = max(1, min(int(days or 7), 30))
    since = (_now() - timedelta(days=days)).isoformat()
    flt: Dict[str, Any] = {"sent_at": {"$gte": since}}
    if source:
        flt["label"] = source
    rows = await db[SEND_LOG].find(flt, {"_id": 0}).sort("sent_at", -1).to_list(max(50, min(int(limit or 300), 1000)))
    conn = await receipts_connected()
    rows = await ticks_for(rows, conn["connected"])
    idx = await _phone_index([r["phone"] for r in rows], [r.get("employee_id") for r in rows])
    flagged = _flagged(rows, idx)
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
    last = await db[DIGEST_LOG].find_one({}, {"_id": 0, "at": 1, "flagged": 1, "recipients": 1, "by": 1}, sort=[("at", -1)])
    return {"days": days, "since": since, "connection": await _connection_block(conn, actor), "summary": summary, "flagged": flagged, "rows": rows, "labels": labels,
            "digest": {"hour_uae": DIGEST_HOUR_UAE, "days": DIGEST_DAYS, "last": last},
            "safety_mode": os.environ.get("SAFETY_MODE", "false").lower() in ("true", "1", "yes")}


@router.get("/for")
async def sends_for(request: Request, ref_type: str, ref_id: str):
    """Sends behind one ticket / purchase request — pt.516: 007 and Super Admin only."""
    await _can_see(request)
    if ref_type == "ticket":
        flt = {"ticket_id": ref_id}
    elif ref_type == "pr":
        flt = {"pr_id": ref_id}
    else:
        raise HTTPException(status_code=400, detail="ref_type must be ticket or pr")
    rows = await db[SEND_LOG].find(flt, {"_id": 0}).sort("sent_at", -1).to_list(100)
    conn = await receipts_connected()
    rows = await ticks_for(rows, conn["connected"])
    _decorate(rows, await _phone_index([r["phone"] for r in rows], [r.get("employee_id") for r in rows]) if rows else {})
    return {"connection": await _connection_block(conn), "rows": rows}


# ───────────────────────────── pt.318 — flagged-numbers digest (10:00 UAE Mon–Sat since pt.569) ─────────────────────────────
async def digest_recipients() -> List[dict]:
    """pt.516 — only the people who may see delivery status: 007 + SuperAdmin role."""
    from routes.procurement_alerts import _contacts
    return await _contacts({"$or": [{"role": "superadmin"}, {"employee_id": {"$in": sorted(BOARD_IDS)}}]})


async def flagged_now(days: int = DIGEST_DAYS) -> List[dict]:
    since = (_now() - timedelta(days=days)).isoformat()
    rows = await db[SEND_LOG].find({"sent_at": {"$gte": since}}, {"_id": 0}).sort("sent_at", -1).to_list(2000)
    if not rows:
        return []
    conn = await receipts_connected()
    rows = await ticks_for(rows, conn["connected"])
    return _flagged(rows, await _phone_index([r["phone"] for r in rows], [r.get("employee_id") for r in rows]))


def _digest_text(flagged: List[dict], first: str, link: str, day_label: str) -> str:
    from routes.procurement_alerts import _ddmmyyyy
    lines = []
    for f in flagged[:12]:
        when = _ddmmyyyy(f["last_at"]) if f.get("last_at") else ""
        why = {"failed": "send failed", "undelivered": "not delivered", "rejected": "rejected by WhatsApp", "awaiting": "no receipt yet"}.get(f["tick"], f["tick"])
        lines.append(f"• {f['name']}{(' #' + f['employee_id']) if f.get('employee_id') else ''} ({f['phone_masked']}) — {why}{(' · ' + plain_reason(f['error'])) if f.get('error') else ''} · last {when} ({f.get('label') or 'alert'}) · {f['fails']} failed of {f['sends']}")
    more = f"\n…and {len(flagged) - 12} more" if len(flagged) > 12 else ""
    return (f"⚠ WhatsApp delivery digest · {day_label} | Hi {first}, {len(flagged)} number{'s' if len(flagged) != 1 else ''} did not get our last WhatsApp message "
            f"(last {DIGEST_DAYS} days):\n" + "\n".join(lines) + more + f"\n\nPlease check the number on the staff record or the WhatsApp account. Board: {link}")


async def run_flagged_digest(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Once a day at 10:00 UAE, Mon–Sat (first minute at/after; pt.569 owner rule — was 11:00 daily); skipped when nothing is flagged. In-app + WhatsApp to IT + 007/107."""
    from routes.procurement_alerts import app_url, _first
    from routes.whatsapp_service import send_whatsapp_text
    from helpers.notifications import create_bulk_notifications
    now_uae = _now() + UAE
    day = now_uae.date().isoformat()
    if not force:
        if now_uae.weekday() == 6 or now_uae.hour < DIGEST_HOUR_UAE:
            return {"skipped": True, "reason": "Sunday / before digest hour"}
        if await db[DIGEST_LOG].find_one({"day": day}):
            return {"skipped": True, "reason": "already ran today"}
    flagged = await flagged_now()
    people = await digest_recipients()
    day_label = now_uae.strftime("%d/%m/%Y")
    link = f"{app_url()}/whatsapp-delivery"
    if dry_run:
        return {"dry_run": True, "day": day, "flagged": flagged, "would_notify": [{"employee_id": p["employee_id"], "name": p["name"], "has_mobile": bool(p.get("mobile"))} for p in people],
                "preview": _digest_text(flagged, "there", link, day_label) if flagged else None}
    rows = []
    if flagged:
        for p in people:
            text = _digest_text(flagged, _first(p.get("name")), link, day_label)
            row = {"employee_id": p["employee_id"], "name": p["name"], "whatsapp": "no mobile"}
            if p.get("mobile"):
                try:
                    r = await send_whatsapp_text(p["mobile"], text, context={"module": "routes.whatsapp_delivery", "kind": "flagged_digest", "employee_id": p["employee_id"]})
                except Exception as e:  # noqa: BLE001
                    r = {"success": False, "error": str(e)}
                row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            rows.append(row)
        try:
            await create_bulk_notifications([p["employee_id"] for p in people], f"WhatsApp digest · {len(flagged)} number{'s' if len(flagged) != 1 else ''} not reached",
                                            f"{len(flagged)} number{'s' if len(flagged) != 1 else ''} did not get our last WhatsApp message in the past {DIGEST_DAYS} days — open the delivery board to check them.",
                                            "wa_delivery_digest", reference_type="wa_delivery", reference_id=day)
        except Exception as e:  # noqa: BLE001
            logger.warning("[wa-digest] in-app notification failed: %s", e)
    await db[DIGEST_LOG].insert_one({"log_id": str(uuid.uuid4()), "day": day, "at": _now().isoformat(), "by": requested_by or "scheduler", "flagged": len(flagged),
                                     "numbers": [{"employee_id": f.get("employee_id"), "phone_masked": f["phone_masked"], "tick": f["tick"]} for f in flagged], "recipients": rows,
                                     "sent": bool(flagged)})
    return {"day": day, "flagged": len(flagged), "sent": len(rows), "recipients": rows, "skipped_empty": not flagged}


class DigestRunIn(BaseModel):
    dry_run: Optional[bool] = False


@router.get("/digest/status")
async def digest_status(request: Request):
    await _can_see(request)
    last = await db[DIGEST_LOG].find_one({}, {"_id": 0}, sort=[("at", -1)])
    people = await digest_recipients()
    return {"hour_uae": DIGEST_HOUR_UAE, "days": DIGEST_DAYS, "last": last, "recipients": [{"employee_id": p["employee_id"], "name": p["name"], "has_mobile": bool(p.get("mobile"))} for p in people]}


@router.post("/digest/run-now")
async def digest_run_now(body: DigestRunIn, request: Request):
    actor = await _can_see(request)
    return await run_flagged_digest(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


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
