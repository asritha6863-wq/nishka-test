"""pt.627 — the person a ticket lands on gets an e-mail (as well as WhatsApp + the app bell), then a reminder e-mail every 24 hours
until they react: anything they do on the ticket in the phone app or the portal, or the 'Checking now' button in the e-mail.
Reminders for the same person that fall due in the same hour go as ONE e-mail. Links are hashed, 7 days, for that person only,
and stop working once the ticket is no longer open with them.
pt.628 — an EMERGENCY ticket whose handler replied and then went quiet for 24 hours is reminded again (every 24 hours until they
do something) · Level 2 / Level 3 get the escalation by e-mail too · `told()` — what the handler was sent, shown on the ticket."""
import hashlib
import hmac
import html
import logging
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from database import db
from routes.procurement_quick_decide import _hhmm, _ip, _page
from routes.ticket_escalation import OPEN_FOR_ESCALATION, UAE, _dt, _qa_to_real, _summary, clock_start, engine_settings, ticket_link

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ticket-handler", tags=["Ticket handler e-mail"])
TOKENS, HEAD = "ticket_handler_tokens", "Nishka One · Helpdesk"
HOURS, DAYS = 24, 7
NOT_A_REPLY = {"created", "approved", "assignee_notified", "handler_reminder"}
FOOT = ("‘Checking now’ needs no sign-in: it opens a one-tap confirm, tells the person who raised the ticket and stops these reminders. "
        "Anything you do on the ticket in the app or the portal stops them too. Until then a reminder comes every 24 hours — "
        "on an emergency ticket also when it goes quiet for 24 hours after your reply.")
ESC_FOOT = "You get this because you are the next level for this kind of ticket (Portal → Ticket Routing). The WhatsApp message and the app bell carry the same alert."
HANDLER_BELLS = ["ticket_assigned", "ticket_reply_nudge", "ticket_desk_reminder", "ticket_training"]
BTN = "display:inline-block;padding:11px 22px;border-radius:999px;font-weight:800;text-decoration:none;font-size:14px;margin:0 8px 8px 0"
_indexed = False


def _live() -> bool:
    return os.environ.get("SAFETY_MODE", "false").strip().lower() not in ("true", "1", "yes")


def _hash(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), ("thandler:" + raw).encode(), hashlib.sha256).hexdigest()


def _base() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


def _age(since: Optional[datetime], now: datetime) -> str:
    h = int((now - since).total_seconds() // 3600) if since else 0
    return f"{h} hour{'' if h == 1 else 's'}" if h < 48 else f"{h // 24} days"


async def _mint(ticket_id: str, eid: str, after: Optional[datetime] = None) -> str:
    """`after` — a 'gone quiet' reminder: only what the handler does after that moment answers this link."""
    global _indexed
    raw, now = secrets.token_urlsafe(24), datetime.now(timezone.utc)
    exp = now + timedelta(days=DAYS)
    await db[TOKENS].insert_one({"token_hash": _hash(raw), "ticket_id": ticket_id, "employee_id": str(eid), "created_at": now, "expires_at": exp,
                                 "purge_at": exp + timedelta(days=30), "used_at": None, "after": after})
    if not _indexed:
        try:
            await db[TOKENS].create_index("purge_at", expireAfterSeconds=0)
            await db[TOKENS].create_index("token_hash")
            _indexed = True
        except Exception:  # noqa: BLE001
            pass
    return f"{_base()}/api/ticket-handler/link/{raw}"


async def acts(t: dict) -> list:
    """Every moment the handler did something on the ticket since it reached them — app or portal, every action is kept on the ticket."""
    h, since = str(t.get("assigned_to") or ""), clock_start(t)
    if not h or not since:
        return []
    times = [_dt(a.get("created_at")) async for a in db.ticket_activity.find({"ticket_id": t["ticket_id"], "performed_by": h}, {"_id": 0, "created_at": 1, "action": 1})
             if a.get("action") not in NOT_A_REPLY]
    times += [_dt(c.get("created_at")) async for c in db.ticket_comments.find({"ticket_id": t["ticket_id"], "created_by": h}, {"_id": 0, "created_at": 1})]
    return sorted(d for d in times if d and d >= since)


async def reacted_at(t: dict) -> Optional[datetime]:
    """The first thing the handler did on the ticket since it reached them."""
    hits = await acts(t)
    return hits[0] if hits else None


async def quiet_since(t: dict, done: list) -> Optional[datetime]:
    """pt.628 — an emergency ticket whose handler has replied: since when nothing has come from them. None while the ticket waits
    for the person who raised it (status 'waiting on store') and that person has not written since."""
    if not done or not t.get("emergency"):
        return None
    last = done[-1]
    if t.get("status") != "waiting_user":
        return last
    theirs = [_dt(c.get("created_at")) async for c in db.ticket_comments.find({"ticket_id": t["ticket_id"], "created_by": str(t.get("created_by") or "")}, {"_id": 0, "created_at": 1})]
    later = [d for d in theirs if d and d > last]
    return max(later) if later else None


async def answered_at(rec: dict, t: dict) -> Optional[datetime]:
    """What already answers a link: anything the handler did (a 'gone quiet' link: anything after the quiet began)."""
    done, after = await acts(t), _dt(rec.get("after"))
    hits = [d for d in done if d > after] if after else done
    return hits[0] if hits else None


def _card(t: dict, link: str, note: str = "", owner: bool = True) -> str:
    """`owner` False — the card for Level 2 / Level 3: who it is assigned to, no 'Checking now' button."""
    from helpers.ticket_what import ticket_what
    e = lambda v: html.escape(str(v or ""))   # noqa: E731
    rows = [("Ticket", t.get("ticket_id")), ("Store", t.get("store_name") or t.get("store_id")), ("About", ticket_what(t)),
            ("Priority", str(t.get("priority") or "").upper() + (" · EMERGENCY" if t.get("emergency") else "")), ("Raised by", t.get("created_by_name")),
            ("Assigned to", "" if owner else t.get("assigned_to_name") or "nobody yet"),
            ("With you since" if owner else "With them since", _hhmm(clock_start(t)) + " GST" if clock_start(t) else "")]
    trs = "".join(f"<tr><td style='padding:4px 10px 4px 0;color:#64748b;white-space:nowrap;vertical-align:top'>{e(k)}</td><td style='padding:4px 0;color:#1E293B'>{e(v)}</td></tr>" for k, v in rows if v)
    desc = str(t.get("description") or "").strip()
    return ("<div style='border:1px solid #E2E8F0;border-radius:12px;padding:14px 16px;margin:0 0 14px;background:#fff'>"
            + (f"<p style='color:#B45309;font-weight:700;margin:0 0 6px;font-size:13px'>{e(note)}</p>" if note else "")
            + f"<p style='margin:0 0 8px;font-size:16px;font-weight:800;color:#1E293B'>{e(t.get('title'))}</p><table style='border-collapse:collapse;font-size:13.5px'>{trs}</table>"
            + (f"<p style='color:#334155;font-size:13px;margin:8px 0 0'>{e(desc[:400])}</p>" if desc else "")
            + "<div style='margin:14px 0 0'>" + (f"<a href='{e(link)}' style='{BTN};background:#0F766E;color:#fff' data-testid='hmail-checking'>✓ Checking now</a>" if owner and link else "")
            + f"<a href='{e(ticket_link(t['ticket_id']))}' style='{BTN};color:#C04365;border:2px solid #C04365' data-testid='hmail-open'>Open the ticket</a></div></div>")


def _mail(head: str, lead: str, cards: str, foot: str = FOOT) -> str:
    return ("<div style='font-family:Segoe UI,Arial,sans-serif;max-width:640px'>"
            f"<h2 style='color:#C04365;margin:0 0 6px'>{html.escape(head)}</h2><p style='color:#334155;margin:0 0 14px'>{html.escape(lead)}</p>{cards}"
            f"<p style='margin:0;font-size:12px;color:#6B7280'>{foot}</p><p style='color:#94A3B8;font-size:12px;margin-top:14px'>Nishka One</p></div>")


async def send_escalation(t: dict, eid: str, level: int, reason: str) -> str:
    """pt.628 — the Level 2 / Level 3 person gets the escalation by e-mail too (next to WhatsApp + the app bell)."""
    from routes.approval_engine import _person, _send_mail
    if await _qa_to_real(t, str(eid)):
        return "skipped (QA ticket)"
    p = await _person(str(eid))
    if not p or not p.get("email"):
        return "no email"
    head = f"Ticket escalated to you (Level {level}) · {t['ticket_id']}" + (" · EMERGENCY" if t.get("emergency") else "")
    lead = f"{str(reason).rstrip('.')}. It is assigned to {t.get('assigned_to_name') or 'nobody yet'} — please look into it."
    return await _send_mail(p, f"[Nishka One] ⚠ {head}", _mail(head, lead, _card(t, "", f"Escalated to Level {level}", owner=False), ESC_FOOT))


async def send_first(ticket: dict, eid: str, whatsapp: Optional[str] = None) -> str:
    """The e-mail that goes with the 'new ticket' WhatsApp + app bell (`whatsapp` — how that WhatsApp went, kept for the ticket's alert status)."""
    from routes.approval_engine import _person, _send_mail
    tid, now = ticket["ticket_id"], datetime.now(timezone.utc)
    p = await _person(str(eid))
    if not p or not p.get("email"):
        res = "no email"
    else:
        head = f"New ticket assigned to you · {tid}" + (" · EMERGENCY" if ticket.get("emergency") else "")
        lead = f"{ticket.get('created_by_name') or 'A colleague'} raised it" + (f" at {ticket.get('store_name') or ticket.get('store_id')}" if ticket.get("store_name") or ticket.get("store_id") else "") \
               + ". It is with you now" + (f" — emergency, resolve by {_hhmm(ticket['emergency_due'])} GST" if ticket.get("emergency") and _dt(ticket.get("emergency_due")) else "") + "."
        res = await _send_mail(p, f"[Nishka One] 🎫 {head}", _mail(head, lead, _card({**ticket, "assigned_at": ticket.get("assigned_at") or now}, await _mint(tid, str(eid)))))
    await db.tickets.update_one({"ticket_id": tid}, {"$set": {"handler_mail": {"to": str(eid), "last_at": now, "n": 0, "log": [{"at": now, "why": "first", "email": res, "whatsapp": whatsapp or ""}]}}})
    return res


async def _quiet_whatsapp(p: Optional[dict], t: dict, h: str, since: datetime, now: datetime) -> str:
    """pt.629 — the WhatsApp that goes with the 'gone quiet' reminder e-mail of an emergency ticket."""
    from routes.whatsapp_service import send_whatsapp_text
    if not p or not p.get("mobile"):
        return "no mobile"
    tid = t["ticket_id"]
    text = (f"⏳ Emergency ticket gone quiet · {_summary(t)} | Nothing has come from you on {tid} for {_age(since, now)}. Please write an update or change the status — "
            f"this reminder comes every 24 hours until you do. | Open: {ticket_link(tid)}")
    try:
        r = await send_whatsapp_text(p["mobile"], text, context={"module": "routes.ticket_handler_mail", "kind": "ticket_quiet_reminder", "ticket_id": tid, "employee_id": h})
    except Exception as e:  # noqa: BLE001
        r = {"success": False, "error": str(e)}
    return "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"


async def run_handler_reminders(force: bool = False, dry_run: bool = False) -> dict:
    """Hourly, inside the helpdesk working hours: every open ticket whose handler has done nothing on it since it reached them, 24 hours after
    the last e-mail (or after it reached them, for tickets from before this) → a reminder e-mail; one e-mail per person.
    pt.628 — an emergency ticket whose handler replied and has been quiet for 24 hours since (and since the last e-mail) is reminded too;
    pt.629 — that one also by WhatsApp, one message per quiet ticket."""
    from routes.approval_engine import _person, _send_mail
    from routes.ticket_approver_alerts import say
    now = datetime.now(timezone.utc)
    if not force and not _live():
        return {"skipped": "preview", "sent": 0}
    s = await engine_settings()
    ws, we = int(s["work_start"]), int(s["work_end"])
    if not force and not (ws <= (now + UAE).hour < we):
        return {"skipped": f"outside {ws:02d}:00–{we:02d}:00 UAE", "sent": 0}
    due, checked = {}, 0
    async for t in db.tickets.find({"status": {"$in": OPEN_FOR_ESCALATION}, "assigned_to": {"$nin": [None, ""]}}, {"_id": 0, "attachments": 0, "setup_checklist": 0}):
        h, since, hm = str(t["assigned_to"]), clock_start(t), t.get("handler_mail") or {}
        mine = hm if since and str(hm.get("to") or "") == h and _dt(hm.get("last_at")) and _dt(hm["last_at"]) >= since else {}
        last = _dt(mine.get("last_at")) or since
        checked += 1
        if not last or await _qa_to_real(t, h):
            continue
        done = await acts(t)
        quiet = await quiet_since(t, done)
        if done and not quiet:
            continue
        if now - (max(quiet, last) if quiet else last) < timedelta(hours=HOURS):
            continue
        due.setdefault(h, []).append((t, mine, quiet))
    out, sent = [], 0
    for h, items in due.items():
        items.sort(key=lambda x: clock_start(x[0]))
        ids, silent = [t["ticket_id"] for t, _, _ in items], [t["ticket_id"] for t, _, q in items if q]
        if dry_run:
            out.append({"employee_id": h, "name": items[0][0].get("assigned_to_name"), "tickets": ids, **({"silent": silent} if silent else {}), "action": "would_remind"})
            continue
        why = lambda t, q: f"emergency ticket, no update from you for {_age(q, now)}" if q else f"no reply from you for {_age(clock_start(t), now)}"   # noqa: E731
        p = await _person(h)
        if not p or not p.get("email"):
            res = "no email"
        else:
            cards = "".join([_card(t, await _mint(t["ticket_id"], h, q), f"Reminder {int(m.get('n') or 0) + 1} · {why(t, q)}") for t, m, q in items])
            one = len(ids) == 1
            if not silent:
                head = f"Reminder · {ids[0]} is waiting for your reply" if one else f"Reminder · {len(ids)} tickets are waiting for your reply"
                lead = f"You have not replied on {'this ticket' if one else 'these tickets'} yet. Press ‘Checking now’, or open the ticket and reply — the reminders stop as soon as you do."
            else:
                head = f"Reminder · emergency ticket {ids[0]} has gone quiet" if one else f"Reminder · {len(ids)} tickets are waiting for you"
                lead = (("This emergency ticket is still open and nothing has come from you for 24 hours or more." if one else "These tickets are still open and waiting for you — an emergency ticket is reminded again when it goes quiet for 24 hours.")
                        + " Press ‘Checking now’, or open the ticket and write an update — the reminders stop as soon as you do.")
            res = await _send_mail(p, f"[Nishka One] ⏳ {head}", _mail(head, lead, cards))
        was = {}
        for t, m, q in items:
            n = int(m.get("n") or 0) + 1
            wa = await _quiet_whatsapp(p, t, h, q, now) if q else None
            entry = {"at": now, "why": "silent" if q else "reminder", "n": n, "email": res, **({"whatsapp": wa} if q else {})}
            await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"handler_mail": {"to": h, "last_at": now, "n": n, "log": ((m.get("log") or []) + [entry])[-30:]}}})
            if res != "no email" or wa not in (None, "no mobile"):
                await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "handler_reminder", "performed_by": "system", "performed_by_name": "Nishka One",
                                                     "details": f"Reminder e-mail {n} to {t.get('assigned_to_name') or h} — {why(t, q).replace(' from you', '')} · {say(res)['text']}"
                                                                + (f" · WhatsApp: {say(wa)['text']}" if q else ""), "created_at": now})
            if q:
                was[t["ticket_id"]] = wa
        sent += 1 if res == "sent" else 0
        out.append({"employee_id": h, "name": items[0][0].get("assigned_to_name"), "tickets": ids, **({"silent": silent, "whatsapp": was} if silent else {}), "email": res})
    return {"checked": checked, "sent": sent, "dry_run": dry_run, "ran_at": now.isoformat(), "results": out}


# ───────────────────────── the page behind 'Checking now' ─────────────────────────
async def _load(token: str) -> tuple:
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    t = await db.tickets.find_one({"ticket_id": rec["ticket_id"]}, {"_id": 0, "attachments": 0, "setup_checklist": 0}) if rec else None
    return rec, t


def _state(rec: Optional[dict], t: Optional[dict]) -> str:
    if not rec or not t:
        return "gone"
    if datetime.now(timezone.utc) > _dt(rec["expires_at"]):
        return "expired"
    if t.get("status") not in OPEN_FOR_ESCALATION:
        return "closed"
    return "ok" if str(t.get("assigned_to") or "") == str(rec.get("employee_id")) else "moved"


def _app_link(tid: str) -> str:
    return f"<a class='alt' href='{html.escape(ticket_link(tid))}' data-testid='thandler-app'>Open the ticket in the Nishka One app</a>"


def _closed(state: str, t: Optional[dict]) -> HTMLResponse:
    tid = html.escape((t or {}).get("ticket_id") or "")
    msg = {"closed": ("Nothing more to do", f"<b>{tid}</b> is no longer open with you ({html.escape(str((t or {}).get('status') or '').replace('_', ' '))})."),
           "moved": ("This ticket is with someone else now", f"<b>{tid}</b> is now with {html.escape(str((t or {}).get('assigned_to_name') or 'another person'))}."),
           "expired": ("This link has expired", f"Buttons work {DAYS} days. Open <b>{tid}</b> in the app to reply.")}.get(state, ("This link is not valid", "Please use the button in the e-mail, or open Helpdesk in the Nishka One app."))
    return _page("Ticket", f"<h1>{msg[0]}</h1><p data-testid='thandler-closed'>{msg[1]}</p>" + (_app_link(t["ticket_id"]) if t else ""), 404 if state == "gone" else 410, head=HEAD)


def _stops(t: dict) -> str:
    return "The reminders for this ticket have stopped" + (" — it is an emergency ticket, so they start again if it goes quiet for 24 hours." if t.get("emergency") else ".")


def _noted(t: dict, at: datetime) -> HTMLResponse:
    return _page("Already noted", f"<h1 class='good'>✓ Already noted</h1><p data-testid='thandler-noted'>You replied on <b>{html.escape(t['ticket_id'])}</b> on {_hhmm(at)} GST. "
                 f"{_stops(t)}</p>" + _app_link(t["ticket_id"]), head=HEAD)


@router.get("/link/{token}", response_class=HTMLResponse)
async def handler_page(token: str):
    rec, t = await _load(token)
    state = _state(rec, t)
    if state != "ok":
        return _closed(state, t)
    done = await answered_at(rec, t) or _dt(rec.get("used_at"))
    if done:
        return _noted(t, done)
    e = lambda v: html.escape(str(v or ""))   # noqa: E731
    dl = "".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in (("Ticket", t["ticket_id"]), ("Store", t.get("store_name") or t.get("store_id")), ("Raised by", t.get("created_by_name")),
                                                             ("With you since", _hhmm(clock_start(t)) + " GST")) if v)
    body = (f"<h1>{e(t.get('title'))}</h1><dl>{dl}</dl><p class='muted'>Replying as <b>{e(t.get('assigned_to_name') or rec['employee_id'])}</b>.</p>"
            f"<form method='post' action='{e('/api/ticket-handler/link/' + token)}' data-testid='thandler-form'>"
            f"<button class='ok' data-testid='thandler-checking' style='font-size:17px;padding:15px'>✓ Checking now</button></form>"
            f"<p class='muted' style='margin-top:10px'>{e(t.get('created_by_name') or 'The person who raised it')} is told that you are checking it, and the reminders for this ticket stop.</p>")
    return _page(f"Reply · {t['ticket_id']}", body + _app_link(t["ticket_id"]), head=HEAD)


@router.post("/link/{token}", response_class=HTMLResponse)
async def handler_submit(token: str, request: Request):
    from routes.ticket_actions import apply_quick_reply
    rec, t = await _load(token)
    state = _state(rec, t)
    if state != "ok":
        return _closed(state, t)
    now = datetime.now(timezone.utc)
    claim = await db[TOKENS].find_one_and_update({"_id": rec["_id"], "used_at": None}, {"$set": {"used_at": now, "used_ip": _ip(request)}})
    done = await answered_at(rec, t) or (None if claim else _dt(rec.get("used_at")))
    if done:
        return _noted(t, done)
    h = str(rec["employee_id"])
    u = await db.users.find_one({"employee_id": h}, {"_id": 0, "name": 1, "role": 1}) or {}
    qr = next((q for q in (await engine_settings())["quick_replies"] if q.get("status") == "in_progress"), {"key": "checking", "label": "Checking now", "status": "in_progress"})
    await apply_quick_reply(t, {"employee_id": h, "name": u.get("name") or t.get("assigned_to_name") or h, "role": u.get("role") or ""}, qr, "from the e-mail")
    return _page("Recorded", f"<h1 class='good'>✓ Noted — thank you</h1><p data-testid='thandler-done'>{html.escape(str(t.get('created_by_name') or 'The person who raised it'))} has been told that you are "
                 f"checking <b>{html.escape(t['ticket_id'])}</b>. {_stops(t)}</p><p class='muted' style='margin-top:12px'>Recorded at {_hhmm(now)} GST.</p>"
                 + _app_link(t["ticket_id"]), head=HEAD)


# ───────────────────────── pt.628 — what the handler was sent (shown on the ticket) ─────────────────────────
async def told(t: dict) -> Optional[dict]:
    """While a ticket is open with a handler: every alert that went to them since it reached them — WhatsApp / e-mail / app bell,
    when, and whether it went — and whether the reminders are still running. Same shape as the approver block."""
    from routes.ticket_approver_alerts import say
    tid, h, since = t.get("ticket_id"), str(t.get("assigned_to") or ""), clock_start(t)
    if t.get("status") not in OPEN_FOR_ESCALATION or not tid or not h or not since:
        return None
    hm = t.get("handler_mail") or {}
    mine = hm if str(hm.get("to") or "") == h and _dt(hm.get("last_at")) and _dt(hm["last_at"]) >= since else {}
    edge = since - timedelta(minutes=3)
    bells = [n async for n in db.notifications.find({"recipient_employee_id": h, "reference_id": tid, "notification_type": {"$in": HANDLER_BELLS}},
                                                    {"_id": 0, "created_at": 1, "is_read": 1}).sort("created_at", 1)]
    bells = [b for b in bells if _dt(b.get("created_at")) and _dt(b["created_at"]) >= edge]
    sent, none = {"ok": True, "text": "Sent"}, {"ok": None, "text": "No record"}
    bell = lambda at: sent if any(abs((_dt(b["created_at"]) - at).total_seconds()) <= 180 for b in bells) else none   # noqa: E731
    first_note = await db.ticket_activity.find_one({"ticket_id": tid, "action": "assignee_notified", "created_at": {"$gte": edge}}, {"_id": 0, "created_at": 1, "details": 1}, sort=[("created_at", -1)])
    m = re.search(r"\(WhatsApp (.+?) \+ in-app\)", str((first_note or {}).get("details") or ""))
    first_wa = "" if not m or m.group(1) == "off" else m.group(1)
    rows = []
    for e in mine.get("log") or []:
        at = _dt(e.get("at"))
        if not at:
            continue
        if e.get("why") == "first":
            rows.append({"at": at, "what": "When the ticket reached them", "whatsapp": say(e["whatsapp"] if "whatsapp" in e else first_wa), "email": say(e.get("email")), "bell": bell(at)})
        else:
            rows.append({"at": at, "what": ("Quiet again — reminder e-mail" if e.get("why") == "silent" else "No reply yet — reminder e-mail") + (f" #{e['n']}" if e.get("n") else ""),
                         "whatsapp": say(e["whatsapp"]) if "whatsapp" in e else None, "email": say(e.get("email")), "bell": None})
    if first_note and not any(r["what"].startswith("When") for r in rows):   # reached them before the e-mail existed, or the e-mail could not be built
        at = _dt(first_note["created_at"])
        rows.append({"at": at, "what": "When the ticket reached them", "whatsapp": say(first_wa), "email": say(""), "bell": bell(at)})
    for x in t.get("reply_nudges") or []:
        at = _dt(x.get("at"))
        r = next((r for r in x.get("notified") or [] if str(r.get("employee_id")) == h), None)
        if at and at >= since and r:
            rows.append({"at": at, "what": f"No reply on an emergency ticket — nudge #{x.get('n')}", "whatsapp": say(r.get("whatsapp")), "email": None, "bell": sent})
    for x in t.get("desk_reminders") or []:
        at = _dt(x.get("at"))
        r = next((r for r in x.get("rows") or [] if str(r.get("employee_id")) == h), None)
        if at and at >= since and r:
            rows.append({"at": at, "what": f"Reminder from {x.get('by_name') or 'the admin'}", "whatsapp": say(r.get("whatsapp")), "email": say(r.get("email")), "bell": sent})
    rows = sorted(rows, key=lambda r: r["at"])[-10:]
    went = [lbl for k, lbl in (("whatsapp", "WhatsApp"), ("email", "e-mail"), ("bell", "the app bell")) if any((x.get(k) or {}).get("ok") for x in rows)]
    last_try = next((x for x in reversed(rows) if x["whatsapp"] is not None), None) or {}
    bad = [f"{lbl}: {last_try[k]['text'][0].lower() + last_try[k]['text'][1:]}" for k, lbl in (("whatsapp", "WhatsApp"), ("email", "e-mail")) if (last_try.get(k) or {}).get("ok") is False]
    reached = "WhatsApp" in went or "e-mail" in went
    name = t.get("assigned_to_name") or h
    first = (str(name).split() or ["The handler"])[0].title()
    if not rows:
        head = f"No alert is on record for {first}"
    else:
        by = went[0] if len(went) == 1 else ", ".join(went[:-1]) + " and " + went[-1] if went else ""
        head = (f"{first} was told by {by}" if reached else f"Only the app bell reached {first}" if went else f"Nothing reached {first}") + (" — " + "; ".join(bad) if bad else "")
    done = await acts(t)
    nxt = lambda base: _hhmm(base + timedelta(hours=HOURS)) + " GST"   # noqa: E731
    if not done:
        notes = [f"No reply from {first} yet — a reminder e-mail goes every 24 hours until they reply (next after {nxt(_dt(mine.get('last_at')) or since)})"]
    else:
        notes = [f"{first} replied on {_hhmm(done[0])} GST" + (f" · last update {_hhmm(done[-1])} GST" if done[-1] != done[0] else "")]
        quiet = await quiet_since(t, done)
        if quiet:
            notes.append(f"Emergency ticket — a reminder e-mail and WhatsApp go again when nothing comes from them for 24 hours (next after {nxt(max(quiet, _dt(mine.get('last_at')) or quiet))})")
        elif t.get("emergency"):
            notes.append("Emergency ticket — it waits for the person who raised it to answer, so no reminder is running")
        else:
            notes.append("The automatic reminder e-mails have stopped")
    b = bells[-1] if bells else None
    return {"kind": "handler", "people": [{"employee_id": h, "name": name, "ok": reached, "headline": head, "rows": [{**r, "at": r["at"].isoformat()} for r in rows],
                                           "bell": {"count": len(bells), "last_at": _dt(b["created_at"]).isoformat(), "opened": bool(b.get("is_read"))} if b else None,
                                           "reminders": None, "requester": None, "mornings": [], "notes": notes, "replied": bool(done)}]}
