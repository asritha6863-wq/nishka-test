# ruff: noqa: E501
"""pt.633 — the WhatsApp credit (the prepaid balance of the e& Nexus account) ran out.
  · the first refused message → Super Admin, 007, the IT team and the Finance head are warned at once by e-mail + app bell
    (never by WhatsApp); three accepted messages in a row → they hear that it is back
  · GET  /api/whatsapp/credit/status — is the credit empty, who was warned, what was refused and not sent again yet
  · POST /api/whatsapp/credit/resend — 007 / Super Admin send the refused approval, roster and ticket messages again, a batch
    per call: mode 'waiting' = only what is still waiting (the latest message per item) · 'all' = everything, as it was written.
Sign-in codes and unlock links are never sent again (they expire and their text is not kept)."""
import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from database import db
from routes import whatsapp_delivery as wd
from routes.whatsapp_delivery import NO_CREDIT_TEXT, is_no_credit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/whatsapp/credit", tags=["whatsapp-credit"])
STATE, KEY = "wa_credit_state", "main"
OK_STREAK = 3                         # accepted sends in a row before the credit counts as back (a single free reply does not)
UAE = timedelta(hours=4)
CUT = 220                             # the log keeps the first 220 characters; the whole text only for refused messages since pt.633
GROUPS = {"approval": "Approvals & purchase requests", "roster": "Duty roster", "ticket": "Helpdesk tickets"}
ROSTER_SOURCES = ("routes.duty_roster", "duty_roster", "helpers.roster_sanity")
CLOSED_TICKET = ("closed", "rejected", "cancelled", "resolved")
STALE_KINDS = ("digest", "daily_plan", "scorecard", "summary")   # yesterday's lists are never 'still waiting'
_cache: Dict[str, Any] = {"empty": None, "at": None}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _live() -> bool:
    return os.environ.get("SAFETY_MODE", "false").strip().lower() not in ("true", "1", "yes")


def _uae(iso: Optional[str]) -> str:
    try:
        return (datetime.fromisoformat(str(iso)) + UAE).strftime("%d/%m/%Y %H:%M")
    except Exception:  # noqa: BLE001
        return "—"


def _kick(coro) -> None:
    from routes.procurement_alerts import kick
    kick(coro)


# ───────────────────────────── the credit state + the warning ─────────────────────────────
async def _is_empty() -> bool:
    at = _cache["at"]
    if at is None or (_now() - at).total_seconds() > 60:
        doc = await db[STATE].find_one({"_id": KEY}, {"empty": 1})
        _cache.update({"empty": bool((doc or {}).get("empty")), "at": _now()})
    return bool(_cache["empty"])


async def note(res: Dict[str, Any]) -> None:
    """After every real send (whatsapp_service.send_whatsapp_text). The first refusal for no credit → the admins are warned, once;
    three accepted sends in a row → they hear it is back, and the next refusal warns again."""
    if res.get("suppressed"):
        return
    now = _now().isoformat()
    if is_no_credit(res.get("error")) or is_no_credit(res.get("nexus_error")):
        upd = {"$set": {"empty": True, "last_refused_at": now, "ok_streak": 0}, "$inc": {"refused": 1}}
        try:
            before = await db[STATE].find_one_and_update({"_id": KEY}, upd, upsert=True)
        except DuplicateKeyError:   # two first refusals in the same moment — the other one made the record
            before = await db[STATE].find_one_and_update({"_id": KEY}, upd)
        _cache.update({"empty": True, "at": _now()})
        if not (before or {}).get("empty"):
            await db[STATE].update_one({"_id": KEY}, {"$set": {"since": now, "refused": 1, "restored_at": None, "alerted_at": None, "alerted": []}})
            _kick(warn_admins(now))
    elif res.get("success") and await _is_empty():
        doc = await db[STATE].find_one_and_update({"_id": KEY, "empty": True}, {"$inc": {"ok_streak": 1}}, return_document=ReturnDocument.AFTER)
        back = bool(doc) and int(doc.get("ok_streak") or 0) >= OK_STREAK
        if back:
            got = await db[STATE].update_one({"_id": KEY, "empty": True}, {"$set": {"empty": False, "restored_at": now}})
            if got.modified_count:
                _kick(tell_back(doc, now))
        if back or not doc:
            _cache.update({"empty": False, "at": _now()})


async def recipients() -> List[dict]:
    """Super Admin, 007, the IT team and the Finance head(s) — the wider list the owner ticked. A preview copy only reaches QA test accounts."""
    from routes.procurement import get_settings
    from routes.procurement_alerts import _contacts
    fin = [str(x) for x in (await get_settings()).get("finance_ids") or []]
    who = {"$or": [{"role": "superadmin"}, {"employee_id": {"$in": ["007", *fin]}}, {"department": {"$regex": "^IT$", "$options": "i"}}]}
    return await _contacts({"$and": [who, {"is_test_account": {"$ne": True}} if _live() else {"is_test_account": True}]})


def _html(head: str, lines: List[str], tone: str) -> str:
    return (f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:560px'><h2 style='color:{tone};margin:0 0 12px'>{head}</h2>"
            + "".join(f"<p style='color:#111;font-size:14px;line-height:1.5;margin:0 0 10px'>{ln}</p>" for ln in lines)
            + "<p style='color:#666;font-size:12px'>Nishka One</p></div>")


async def _tell(people: List[dict], title: str, text: str, notif_type: str, ref: str, subject: str, html: str) -> List[dict]:
    """App bell to each person + ONE e-mail to all of them (so each sees who else knows)."""
    from helpers.notifications import create_bulk_notifications
    from routes.email_service import send_email
    rows = [{"employee_id": p["employee_id"], "name": p.get("name"), "bell": "sent", "email": "no email"} for p in people]
    if not rows:
        return rows
    try:
        await create_bulk_notifications([r["employee_id"] for r in rows], title, text, notif_type, reference_type="wa_delivery", reference_id=ref)
    except Exception as e:  # noqa: BLE001
        for r in rows:
            r["bell"] = f"failed: {e}"
    to = list(dict.fromkeys(p["email"] for p in people if p.get("email")))
    if to:
        try:
            r = await send_email(to, subject, html)
        except Exception as e:  # noqa: BLE001
            r = {"success": False, "error": str(e)}
        res = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
        for row, p in zip(rows, people):
            if p.get("email"):
                row["email"] = res
    return rows


async def warn_admins(since: str) -> List[dict]:
    when = _uae(since)
    text = (f"WhatsApp refused a message at {when} (UAE): the credit of the WhatsApp account (e& Nexus) is used up. "
            "Nothing goes out on WhatsApp until it is topped up — sign-in codes still arrive by e-mail.")
    people = await recipients()
    names = ", ".join(str(p.get("name") or p["employee_id"]).title() for p in people)
    html = _html(NO_CREDIT_TEXT, [text, "<b>What to do:</b> top up the e& Nexus balance now. When WhatsApp works again you will hear it here, and 007 or a Super Admin "
                                        "can send the refused approval, roster and ticket messages again from the app (WhatsApp Delivery → Refused while the credit was empty).",
                                  f"This warning went to: {names}."], "#B91C1C")
    rows = await _tell(people, NO_CREDIT_TEXT, text, "wa_credit_empty", since, "[Nishka One] WhatsApp credit has run out — please top up", html)
    await db[STATE].update_one({"_id": KEY}, {"$set": {"alerted_at": _now().isoformat(), "alerted": rows}})
    logger.warning("[wa-credit] the WhatsApp credit ran out at %s UAE — warned %s", when, [r["employee_id"] for r in rows])
    return rows


async def tell_back(st: dict, now: str) -> List[dict]:
    n = int(st.get("refused") or 0)
    text = (f"WhatsApp accepts messages again since {_uae(now)} (UAE). {n} message{'s were' if n != 1 else ' was'} refused from {_uae(st.get('since') or now)}. "
            "They are not sent again by themselves: 007 or a Super Admin opens WhatsApp Delivery in the app → 'Refused while the credit was empty' "
            "to send the approval, roster and ticket messages again.")
    rows = await _tell(await recipients(), "WhatsApp is working again", text, "wa_credit_back", now, "[Nishka One] WhatsApp is working again",
                       _html("WhatsApp is working again", [text], "#047857"))
    await db[STATE].update_one({"_id": KEY}, {"$set": {"back_told_at": _now().isoformat()}})
    logger.info("[wa-credit] WhatsApp accepts messages again — told %s", [r["employee_id"] for r in rows])
    return rows


# ───────────────────────────── what was refused ─────────────────────────────
def group_of(r: dict) -> str:
    """approval · roster · ticket — '' for everything that is never sent again (sign-in codes, reports, other alerts)."""
    src, kind = str(r.get("source") or ""), str(r.get("kind") or "")
    if src in wd._SECRET_SOURCES:
        return ""
    if src in ROSTER_SOURCES:
        return "roster"
    if "approv" in kind or src in ("routes.approval_engine", "routes.approval_digest") or (src == "routes.procurement_alerts" and r.get("pr_id")):
        return "approval"
    if src.startswith("routes.ticket") or r.get("ticket_id"):
        return "ticket"
    return ""


async def refused(days: int) -> List[dict]:
    """Refused for no credit in the last `days` and not sent again yet (oldest first), each with its `group`."""
    since = (_now() - timedelta(days=days)).isoformat()
    rows = []
    async for r in db[wd.SEND_LOG].find({"sent_at": {"$gte": since}, "success": False, "suppressed": {"$ne": True}, "resent_at": None, "resend_of": None}, {"_id": 0}).sort("sent_at", 1):
        g = group_of(r)
        if g and is_no_credit(r.get("error")):
            rows.append({**r, "group": g})
    return rows


def _body(r: dict) -> str:
    return str(r.get("full_text") or r.get("message") or "")


def _ticket_of(r: dict) -> str:
    if r.get("ticket_id"):
        return str(r["ticket_id"])
    m = re.search(r"\bTKT-[A-Z0-9]+(?:-[A-Z0-9]+)*", _body(r)) if r.get("group") in ("approval", "ticket") else None
    return m.group(0) if m else ""


def _item(r: dict) -> str:
    """What the message is about — one purchase request, one ticket, one roster week (else: its kind)."""
    if r["group"] == "roster":
        m = re.search(r"\d{2}/\d{2}\s*[–-]\s*(?:[A-Za-z]{3} )?\d{2}/\d{2}", _body(r))
        return f"{r.get('kind') or ''}:{m.group(0) if m else ''}"
    return str(r.get("pr_id") or _ticket_of(r) or r.get("kind") or "")


def plan(rows: List[dict], mode: str) -> List[dict]:
    """The messages to send, oldest first. 'all': each text once per number. 'waiting': the latest message per person and item.
    `covers` = the refused log rows one message stands for (all of them are marked when it goes)."""
    out: Dict[tuple, dict] = {}
    for r in rows:
        key = (r["phone"], r.get("message")) if mode == "all" else (r["phone"], r["group"], _item(r))
        prev = out.pop(key, None)
        out[key] = {**r, "covers": [*(prev["covers"] if prev else []), r["log_id"]]}
    return sorted(out.values(), key=lambda r: r["sent_at"])


def _askable(r: dict) -> bool:
    kind = str(r.get("kind") or "")
    return not any(t in kind for t in STALE_KINDS) and (r["group"] != "approval" or "approv" in kind)


def _last_day(r: dict) -> Optional[date]:
    """The last day (dd/mm) the text names, in the year nearest to the day it was written."""
    sent = (datetime.fromisoformat(r["sent_at"]) + UAE).date()
    days = []
    for d, m in re.findall(r"\b(\d{2})/(\d{2})\b", _body(r)):
        for y in (sent.year - 1, sent.year, sent.year + 1):
            try:
                c = date(y, int(m), int(d))
            except ValueError:
                continue
            if abs((c - sent).days) <= 183:
                days.append(c)
    return max(days) if days else None


async def _waiting(r: dict, memo: dict) -> bool:
    """Is what this message asked for still waiting? Purchase request: still at an approval step this person gives · ticket: still
    open (an approval ask: still waiting for this person) · roster: a day it names has not passed."""
    eid, g = str(r.get("employee_id") or ""), r["group"]
    if g == "roster":
        last = _last_day(r)
        return bool(last) and last >= (_now() + UAE).date()
    if r.get("pr_id"):
        from routes import procurement as P
        from routes.procurement_alerts import stage_approvers
        if "settings" not in memo:
            memo["settings"] = await P.get_settings()
        k = "pr:" + str(r["pr_id"])
        if k not in memo:
            pr = await db.proc_requisitions.find_one({"pr_id": r["pr_id"]}, {"_id": 0, "history": 0})
            memo[k] = {str(p["employee_id"]) for p in await stage_approvers(pr["status"], memo["settings"], pr)} if pr and pr.get("status") in P.PR_STAGES else set()
        return eid in memo[k]
    tid = _ticket_of(r)
    if tid:
        k = "t:" + tid
        if k not in memo:
            memo[k] = await db.tickets.find_one({"ticket_id": tid}, {"_id": 0, "status": 1, "pending_approval_by": 1}) or {}
        t = memo[k]
        if not t or t.get("status") in CLOSED_TICKET:
            return False
        if g == "approval":
            return t.get("status") == "pending_approval" and (str(t.get("pending_approval_by") or "") == eid or bool(
                await db.approval_requests.find_one({"kind": "ticket", "ref": tid, "employee_id": eid, "open": True}, {"_id": 1})))
        return True
    if g == "approval" and eid:   # an ask logged without its item → the person still has an open ask of that kind
        return bool(await db.approval_requests.find_one({"employee_id": eid, "open": True, "notif_type": r.get("kind")}, {"_id": 1}))
    return False


async def candidates(mode: str, days: int, rows: Optional[List[dict]] = None) -> List[dict]:
    rows = rows if rows is not None else await refused(days)
    if mode == "all":
        return plan(rows, "all")
    memo: dict = {}
    return [c for c in plan([r for r in rows if _askable(r)], "waiting") if await _waiting(c, memo)]


def text_of(r: dict) -> str:
    """The text to send: the whole message when it was kept; a message refused before pt.633 only has its first 220 characters —
    that goes out with a link to the request / ticket / app for the rest."""
    if r.get("full_text"):
        return str(r["full_text"])
    msg = str(r.get("message") or "")
    if len(msg) < CUT:
        return msg
    from routes.procurement_alerts import app_url, pr_link
    from routes.ticket_escalation import ticket_link
    tid = _ticket_of(r)
    link = pr_link(r["pr_id"]) if r.get("pr_id") else ticket_link(tid) if tid else app_url()
    head = msg.rsplit(None, 1)[0]                                  # the last word may be cut in the middle
    head = re.sub(r"\s*\|?\s*[^|:]{0,30}:\s*$", "", head).rstrip(" |·—-,;")   # a label left without its link ('| Open:')
    return f"{head}… | Open Nishka One for the rest: {link}"


# ───────────────────────────── endpoints ─────────────────────────────
async def _ensure_index() -> None:
    if not _cache.get("indexed"):
        await db[wd.SEND_LOG].create_index([("sent_at", -1)], name="wa_send_at")
        _cache["indexed"] = True


@router.get("/status")
async def status(request: Request, days: int = 7):
    await wd._can_see(request)
    await _ensure_index()
    days = max(1, min(int(days or 7), 30))
    st = await db[STATE].find_one({"_id": KEY}, {"_id": 0}) or {}
    rows = await refused(days)
    everything, waiting = plan(rows, "all"), await candidates("waiting", days, rows)
    wait_ids = {c["log_id"] for c in waiting}
    idx = await wd._phone_index([r["phone"] for r in everything], [r.get("employee_id") for r in everything]) if everything else {}
    shown = []
    for c in reversed(everything[-80:]):
        who = idx.get(c["phone"]) or idx.get("#" + str(c.get("employee_id") or "")) or {}
        shown.append({"log_id": c["log_id"], "name": who.get("name") or "(unknown number)", "employee_id": c.get("employee_id") or who.get("employee_id"), "phone_masked": c.get("phone_masked"),
                      "group": c["group"], "label": GROUPS[c["group"]], "kind": c.get("kind"), "sent_at": c["sent_at"], "text": text_of(c)[:400],
                      "short": not c.get("full_text") and len(str(c.get("message") or "")) >= CUT, "waiting": c["log_id"] in wait_ids, "copies": len(c["covers"])})
    return {"empty": bool(st.get("empty")), "text": NO_CREDIT_TEXT, "since": st.get("since"), "last_refused_at": st.get("last_refused_at"), "refused_since": int(st.get("refused") or 0),
            "restored_at": st.get("restored_at"), "alerted_at": st.get("alerted_at"), "alerted": st.get("alerted") or [],
            "warn_list": [{"employee_id": p["employee_id"], "name": p.get("name"), "email": bool(p.get("email"))} for p in await recipients()],
            "days": days, "refused": {"messages": len(rows), "people": len({r["phone"] for r in rows}), "from": rows[0]["sent_at"] if rows else None, "to": rows[-1]["sent_at"] if rows else None},
            "groups": [{"key": k, "label": v, "count": sum(1 for c in everything if c["group"] == k), "waiting": sum(1 for c in waiting if c["group"] == k)} for k, v in GROUPS.items()],
            "all": len(everything), "waiting": len(waiting), "rows": shown, "safety_mode": not _live()}


async def resend_batch(mode: str, days: int, limit: int, by: str) -> dict:
    """Send up to `limit` refused messages again. Stops at once when the credit is still empty or when this server never sends
    (preview) — nothing is marked then, so the same messages are offered again."""
    from routes.whatsapp_service import send_whatsapp_text
    cand = await candidates(mode, days)
    out: Dict[str, Any] = {"mode": mode, "sent": 0, "held": 0, "muted": 0, "failed": 0, "stopped": None, "left": 0}
    done = 0
    for c in cand:
        if done >= limit:
            break
        mark = {"resent_at": _now().isoformat(), "resent_by": by, "resend_mode": mode}
        got = await db[wd.SEND_LOG].update_many({"log_id": {"$in": c["covers"]}, "resent_at": None}, {"$set": mark})
        if not got.modified_count:   # somebody else is sending it right now
            continue
        try:
            res = await send_whatsapp_text(c["phone"], text_of(c), context={"module": c.get("source"), "kind": c.get("kind"), "employee_id": c.get("employee_id"), "pr_id": c.get("pr_id"),
                                                                           "ticket_id": c.get("ticket_id"), "resend_of": c["log_id"], "by": by})
        except Exception as e:  # noqa: BLE001
            res = {"success": False, "error": str(e)[:200]}
        muted = bool(res.get("suppressed")) and res.get("reason") == "muted_by_preference"
        stop = "no_credit" if is_no_credit(res.get("error")) else "preview" if res.get("suppressed") and not muted else None
        if stop:
            await db[wd.SEND_LOG].update_many({"log_id": {"$in": c["covers"]}, **mark}, {"$unset": {k: "" for k in mark}})
            out["stopped"] = stop
            break
        done += 1
        if res.get("success"):
            out["held" if res.get("held") else "sent"] += 1
            await db[wd.SEND_LOG].update_many({"log_id": {"$in": c["covers"]}}, {"$set": {"recovered": True}})
        elif muted:
            out["muted"] += 1
        else:
            out["failed"] += 1
            await db[wd.SEND_LOG].update_many({"log_id": {"$in": c["covers"]}}, {"$set": {"resend_error": str(res.get("error") or res.get("reason") or "failed")[:200]}})
    out["left"] = max(0, len(cand) - done)
    return out


class ResendIn(BaseModel):
    mode: str = "waiting"
    days: int = 7
    limit: int = 25


@router.post("/resend")
async def resend(body: ResendIn, request: Request):
    actor = await wd._can_see(request)
    if body.mode not in ("waiting", "all"):
        raise HTTPException(status_code=400, detail="Pick 'only what is still waiting' or 'everything refused'")
    res = await resend_batch(body.mode, max(1, min(int(body.days or 7), 30)), max(1, min(int(body.limit or 25), 40)), str(actor.get("employee_id") or ""))
    logger.info("[wa-credit] resend (%s) by %s → %s", body.mode, actor.get("employee_id"), res)
    return res
