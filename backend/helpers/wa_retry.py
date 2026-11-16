"""pt.532 — WhatsApp retry when the provider is briefly down: 3 tries over about 15 minutes (now · +3 min · +15 min).
After the last failed try the person gets an e-mail copy (unless an e-mail already reached them around the same time)."""
import asyncio
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from database import db

logger = logging.getLogger(__name__)
QUEUE = "whatsapp_retry_queue"
RETRY_AFTER_MIN = (3, 12)          # minutes after the previous try → tries 2 and 3 (≈ 15 min in total)
MAX_TRIES = 1 + len(RETRY_AFTER_MIN)
_TRANSIENT = ("502", "503", "504", "bad gateway", "service unavailable", "gateway timeout", "timed out", "timeout", "temporarily",
              "connection", "connecterror", "connect error", "readerror", "remoteprotocolerror", "too many requests", "429", "rate limit")
_task: Optional[asyncio.Task] = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def is_transient(res: Dict[str, Any]) -> bool:
    """A provider outage / overload (worth another try) — not a wrong number, an expired key or a missing template."""
    if res.get("success") or res.get("suppressed"):
        return False
    status = res.get("http_status")
    if isinstance(status, int) and (status == 429 or status >= 500 or status == 0):
        return True
    err = str(res.get("error") or res.get("reason") or "").lower()
    return any(t in err for t in _TRANSIENT)


async def enqueue(phone: str, text: str, ctx: Dict[str, Any], caller: str, res: Dict[str, Any]) -> str:
    rid = str(uuid.uuid4())
    await db[QUEUE].insert_one({
        "retry_id": rid, "phone": phone, "text": text, "ctx": {k: v for k, v in ctx.items() if not str(k).startswith("_")}, "caller": caller,
        "tries": 1, "status": "pending", "first_at": _now().isoformat(), "next_at": (_now() + timedelta(minutes=RETRY_AFTER_MIN[0])).isoformat(),
        "last_error": str(res.get("error") or res.get("reason") or "")[:300]})
    return rid


async def _email_copy(job: dict) -> str:
    """Last try failed → send the same text by e-mail to the employee (skipped when an e-mail reached them within 30 min)."""
    from helpers.security_alerts import login_alert_email
    from routes.email_service import send_email
    eid = str((job.get("ctx") or {}).get("employee_id") or "")
    if not eid:
        return "no employee"
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "work_email": 1, "email": 1, "personal_email": 1})
    email = (login_alert_email(u)[0] if u else None) or ""
    if not email:
        return "no e-mail on the profile"
    since = (datetime.fromisoformat(job["first_at"]) - timedelta(minutes=30)).isoformat()
    if await db.email_log.find_one({"to": email, "status": "sent", "sent_at": {"$gte": since}}, {"_id": 1}):
        return "already e-mailed"
    body = (f"<p>Hi {(u.get('name') or '').split(' ')[0].title() or 'there'},</p><p>WhatsApp was down, so here is the message by e-mail:</p>"
            f"<blockquote style='border-left:3px solid #C04365;padding:6px 12px;color:#111'>{str(job.get('text') or '').replace(chr(10), '<br>')}</blockquote>"
            "<p style='color:#666;font-size:12px'>Nishka One</p>")
    r = await send_email([email], "[Nishka One] Message (WhatsApp was unavailable)", body)
    return "e-mailed" if r.get("success") else ("suppressed" if r.get("suppressed") else f"e-mail failed: {r.get('error')}")


async def _finish(job: dict, ok: bool, err: str = "") -> None:
    upd: Dict[str, Any] = {"status": "sent" if ok else "failed", "done_at": _now().isoformat(), "last_error": None if ok else err[:300]}
    if ok:
        from routes.whatsapp_delivery import SEND_LOG
        await db[SEND_LOG].update_many({"retry_id": job["retry_id"], "success": False}, {"$set": {"recovered": True}})
    else:
        upd["email_fallback"] = await _email_copy(job)
    await db[QUEUE].update_one({"retry_id": job["retry_id"]}, {"$set": upd})


async def run_due(limit: int = 50, query: Optional[dict] = None) -> dict:
    """Send every retry that is due (claimed one at a time, safe with several workers). `query` narrows the jobs (tests)."""
    from routes.whatsapp_delivery import log_send
    from routes.whatsapp_service import _send_whatsapp_text
    done = {"sent": 0, "failed": 0, "requeued": 0}
    for _ in range(limit):
        now = _now()
        job = await db[QUEUE].find_one_and_update(
            {**(query or {}), "$or": [{"status": "pending", "next_at": {"$lte": now.isoformat()}},
                                      {"status": "sending", "claimed_at": {"$lt": (now - timedelta(minutes=5)).isoformat()}}]},
            {"$set": {"status": "sending", "claimed_at": now.isoformat()}, "$inc": {"tries": 1}}, return_document=True)
        if not job:
            break
        try:
            res = await _send_whatsapp_text(job["phone"], job["text"])
        except Exception as e:  # noqa: BLE001
            res = {"success": False, "error": str(e)[:300]}
        last = job["tries"] >= MAX_TRIES
        will_retry = not res.get("success") and not last and is_transient(res)
        await log_send(job["phone"], job["text"], res, job.get("caller") or "", {**(job.get("ctx") or {}), "retry_id": job["retry_id"], "attempt": job["tries"],
                                                                               "will_retry": will_retry})
        if res.get("success"):
            await _finish(job, True)
            done["sent"] += 1
        elif will_retry:
            nxt = now + timedelta(minutes=RETRY_AFTER_MIN[min(job["tries"] - 1, len(RETRY_AFTER_MIN) - 1)])
            await db[QUEUE].update_one({"retry_id": job["retry_id"]}, {"$set": {"status": "pending", "next_at": nxt.isoformat(),
                                                                               "last_error": str(res.get("error") or "")[:300]}})
            done["requeued"] += 1
        else:
            await _finish(job, False, str(res.get("error") or res.get("reason") or "failed"))
            done["failed"] += 1
    return done


async def day_summary(start: datetime, end: datetime) -> Dict[str, int]:
    """pt.533 — WhatsApp failures in [start, end): messages that failed (first try), how many of them were wrong numbers,
    how many were retried, got through on a retry, went by e-mail instead, or never reached the person."""
    from routes.whatsapp_delivery import SEND_LOG, plain_reason, receipts_connected, ticks_for
    a, b = start.astimezone(timezone.utc).isoformat(), end.astimezone(timezone.utc).isoformat()
    rows = [r async for r in db[SEND_LOG].find({"sent_at": {"$gte": a, "$lt": b}, "suppressed": {"$ne": True}, "attempt": {"$in": [None, 1]}},
                                               {"_id": 0, "message": 0}).limit(20000)]
    rows = await ticks_for(rows, (await receipts_connected())["connected"])
    failed = [r for r in rows if r.get("tick") in ("failed", "undelivered", "rejected")]
    wrong = sum(1 for r in failed if plain_reason(r.get("tick_error") or r.get("error") or r.get("tick")).startswith("Mobile number"))
    jobs = [j async for j in db[QUEUE].find({"first_at": {"$gte": a, "$lt": b}}, {"_id": 0, "status": 1, "email_fallback": 1})]
    emailed = sum(1 for j in jobs if j.get("status") == "failed" and j.get("email_fallback") == "e-mailed")
    return {"failed": len(failed), "wrong_numbers": wrong, "retried": len(jobs), "recovered": sum(1 for j in jobs if j.get("status") == "sent"),
            "emailed": emailed, "lost": sum(1 for j in jobs if j.get("status") == "failed") - emailed, "pending": sum(1 for j in jobs if j.get("status") in ("pending", "sending"))}


def summary_line(sm: Dict[str, int]) -> str:
    """One line for 007's morning briefing — empty when nothing failed."""
    if not sm.get("failed"):
        return ""
    line = f"• WhatsApp yesterday: {sm['failed']} message{'s' if sm['failed'] != 1 else ''} failed"
    if sm.get("wrong_numbers"):
        line += f" ({sm['wrong_numbers']} wrong number{'s' if sm['wrong_numbers'] != 1 else ''})"
    if sm.get("retried"):
        line += f" · {sm['retried']} retried → {sm['recovered']} went through, {sm['emailed']} sent by e-mail instead"
        if sm.get("lost"):
            line += f", {sm['lost']} not reached"
    else:
        line += " · none needed a retry (no WhatsApp outage)"
    return line + "."


async def yesterday_line(now_uae: datetime) -> str:
    """Yesterday (UAE calendar day) in one line — '' when no WhatsApp failed."""
    today = now_uae.replace(hour=0, minute=0, second=0, microsecond=0)
    return summary_line(await day_summary(today - timedelta(days=1), today))


async def _loop() -> None:
    logger.info("[wa-retry] WhatsApp retry worker started (3 tries over ~15 min)")
    while True:
        try:
            await run_due()
        except Exception as e:  # noqa: BLE001
            logger.warning("[wa-retry] run failed: %s", e)
        await asyncio.sleep(60)


def start_retry_worker() -> None:
    global _task
    if os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes"):
        return  # preview pods share the live DB — never pick up production's retries
    _task = asyncio.ensure_future(_loop())
