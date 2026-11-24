"""pt.507 — one-tap Approve / Reject for every ticket approval, from the WhatsApp alert (store manager, store / cluster director,
HO department head, payment-correction approver). A hashed, single-use token per (ticket, approver), valid 7 days; it dies as
soon as the ticket is no longer waiting for that person. GET only shows the page (link previews never decide); POST decides
under the approver's name. Reject needs a short reason — the person who raised the ticket sees it."""
import hashlib
import hmac
import html
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse

from database import db
from routes.procurement_quick_decide import _NEED_NOTE_JS, _hhmm, _ip, _page, _utc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ticket-decide", tags=["Ticket quick decide"])
TOKENS = "ticket_decide_tokens"
DAYS = 7
HEAD = "Nishka One · Helpdesk"
_indexed = False


def _hash(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), ("ticket:" + raw).encode(), hashlib.sha256).hexdigest()


def _base() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


def _url(raw: str) -> str:
    return f"{_base()}/api/ticket-decide/{raw}"


def _rel(raw: str) -> str:
    """Links inside the page stay on the host that served it."""
    return f"/api/ticket-decide/{raw}"


async def make_links(ticket: dict, approver_id: str) -> Optional[dict]:
    """A fresh link for this approver (older unused ones for the same ticket are retired)."""
    if not approver_id or not _base() or not ticket.get("ticket_id"):
        return None
    now = datetime.now(timezone.utc)
    raw = secrets.token_urlsafe(24)
    tid = ticket["ticket_id"]
    await db[TOKENS].update_many({"ticket_id": tid, "employee_id": approver_id, "used_at": None}, {"$set": {"used_at": now, "superseded": True}})
    exp = now + timedelta(days=DAYS)
    await db[TOKENS].insert_one({"token_hash": _hash(raw), "ticket_id": tid, "employee_id": approver_id, "created_at": now,
                                 "expires_at": exp, "purge_at": exp + timedelta(days=30), "used_at": None})  # kept a month past expiry → 'expired' page, not 'not valid'
    global _indexed
    if not _indexed:
        try:
            await db[TOKENS].create_index("purge_at", expireAfterSeconds=0)
            await db[TOKENS].create_index("token_hash")
            _indexed = True
        except Exception:  # noqa: BLE001
            pass
    return {"approve": _url(raw) + "?a=approve", "reject": _url(raw) + "?a=reject"}


def _state(rec: dict, t: Optional[dict]) -> str:
    if not t:
        return "gone"
    if rec.get("used_at"):
        return "superseded" if rec.get("superseded") else "used"
    if datetime.now(timezone.utc) > _utc(rec["expires_at"]):
        return "expired"
    if t.get("status") != "pending_approval" or (str(t.get("pending_approval_by") or "") != rec["employee_id"] and rec["employee_id"] not in (t.get("pending_approval_ids") or [])):
        return "moved"
    return "ok"


def _app_link(tid: str) -> str:
    from routes.ticket_escalation import ticket_link
    return f"<a class='alt' href='{html.escape(ticket_link(tid))}' data-testid='tdecide-app'>Open the ticket in the app</a>"


def _closed(state: str, rec: dict, t: Optional[dict]) -> HTMLResponse:
    tid = html.escape(rec.get("ticket_id") or "")
    app = _app_link(rec["ticket_id"]) if t else ""
    if state == "moved":
        who = t.get("pending_approval_by_name")
        now = f"it is now waiting for <b>{html.escape(who)}</b>" if t.get("status") == "pending_approval" and who else f"it is now <b>{html.escape(str(t.get('status') or '').replace('_', ' '))}</b>"
        msg = ("Nothing to decide", f"<b>{tid}</b> has moved on — {now}.")
    else:
        msg = {"used": ("✓ Already recorded", f"You already decided on <b>{tid}</b> from this link."),
               "superseded": ("This link was replaced", f"A newer message for <b>{tid}</b> has a fresh link — please use that one or open the app."),
               "expired": ("This link has expired", f"One-tap links last {DAYS} days. Open <b>{tid}</b> in the app to decide.")}.get(state, ("This link is not valid", "It may have expired. Open Helpdesk → Pending approvals in the Nishka One app."))
    return _page(msg[0], f"<h1>{msg[0]}</h1><p data-testid='tdecide-closed'>{msg[1]}</p>{app}", 404 if state == "gone" else 410, head=HEAD)


def _rows(t: dict) -> list:
    fe = t.get("for_employee") or {}
    pm = t.get("payment_correction") or {}
    chain = " → ".join(f"{s['label']}: {(s.get('by_name') or s['name']).split(' (')[0].title()} ({'approved' if s.get('state') == 'approved' else 'waiting'})" for s in (t.get("store_flow") or {}).get("steps") or [])
    created = t.get("created_at")
    from helpers.ticket_what import ticket_what
    what = ticket_what(t)   # pt.588 — "Request: New software" right under the type
    rows = [("Ticket", t.get("ticket_id")), ("Store", t.get("store_name") or t.get("store_id")), ("Type", t.get("type_name")), ("Request", what if what != t.get("type_name") else None), ("Priority", str(t.get("priority") or "").upper() + (" · EMERGENCY" if t.get("emergency") else "")),
            ("Raised by", f"{t.get('created_by_name')}" + (f" · {_hhmm(created)}" if created else "")), ("For", fe.get("name") if fe.get("employee_id") and fe.get("employee_id") != t.get("created_by") else None),
            ("Invoice", f"{pm.get('invoice_no')} · AED {pm.get('amount')} · {pm.get('wrong_mode')} → {pm.get('correct_mode')}" if pm.get("invoice_no") else None),
            ("Approvals", chain or None), ("Title", t.get("title"))]
    return [(k, v) for k, v in rows if v]


def _form(token: str, rec: dict, t: dict, who: str, mode: str = "", error: str = "", note: str = "") -> HTMLResponse:
    dl = "".join(f"<dt>{html.escape(str(k))}</dt><dd>{html.escape(str(v))}</dd>" for k, v in _rows(t))
    desc = (t.get("description") or "").strip()
    desc_html = f"<div class='note'>{html.escape(desc[:600])}{'…' if len(desc) > 600 else ''}</div>" if desc and desc != t.get("title") else ""
    err = f"<div class='note' style='border-left-color:#B91C1C;background:#FEF2F2' data-testid='tdecide-error'>{html.escape(error)}</div>" if error else ""
    head = (f"<h1>Approve {html.escape(t['ticket_id'])}?</h1><dl>{dl}</dl>{desc_html}"
            f"<p class='muted'>Deciding as <b>{html.escape(who)}</b> · this link works once and expires {_hhmm(rec['expires_at'])} GST.</p>{err}")
    action = html.escape(_rel(token))
    need = "<p id='decide-need-note' class='bad' style='display:none;font-size:13px;font-weight:700' data-testid='tdecide-need-note'>Please type a short reason first.</p>"
    if mode == "reject":
        form = (f"<form method='post' action='{action}' data-testid='tdecide-form'><div class='lbl'>Reason for rejecting (required — the person who raised it sees it)</div>"
                f"<textarea name='note' autofocus placeholder='e.g. Already fixed / raise it under Finance / not needed' data-testid='tdecide-note'>{html.escape(note)}</textarea>{need}"
                f"<button class='rej' name='action' value='reject' data-need-note='1' data-testid='tdecide-reject'>✕ Reject with this reason</button></form>"
                f"<a class='alt' href='{html.escape(_rel(token) + '?a=approve')}' data-testid='tdecide-switch-approve'>Approve instead</a>")
    else:
        form = (f"<form method='post' action='{action}' data-testid='tdecide-form'>"
                f"<button class='ok' name='action' value='approve' data-testid='tdecide-approve'>✓ Approve</button></form>"
                f"<a class='alt' style='color:#B91C1C' href='{html.escape(_rel(token) + '?a=reject')}' data-testid='tdecide-switch-reject'>✕ Reject instead</a>")
    return _page(f"{'Reject' if mode == 'reject' else 'Approve'} · {t['ticket_id']}", head + form + _app_link(t["ticket_id"]) + _NEED_NOTE_JS, 400 if error else 200, head=HEAD)


async def _load(token: str) -> tuple:
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    t = await db.tickets.find_one({"ticket_id": rec["ticket_id"]}, {"_id": 0, "attachments": 0}) if rec else None
    return rec, t


async def _name(eid: str) -> str:
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1}) or {}
    return u.get("name") or eid


def _not_recorded(token: str, rec: dict, t: dict, why: str) -> HTMLResponse:
    back = f"<a class='alt' href='{html.escape(_rel(token))}' data-testid='tdecide-retry'>← Back and try again</a>"
    return _page("Could not record", f"<h1 class='bad'>Could not record your decision</h1><p data-testid='tdecide-error'>{html.escape(why)}</p>{back}{_app_link(t['ticket_id'])}", 400, head=HEAD)


@router.get("/{token}", response_class=HTMLResponse)
async def ticket_decide_page(token: str, a: str = ""):
    rec, t = await _load(token)
    if not rec:
        return _closed("gone", {}, None)
    state = _state(rec, t)
    if state != "ok":
        return _closed(state, rec, t)
    return _form(token, rec, t, await _name(rec["employee_id"]), "reject" if a == "reject" else "")


@router.post("/{token}", response_class=HTMLResponse)
async def ticket_decide(token: str, request: Request, action: str = Form(...), note: str = Form("")):
    from routes.tickets import approve_ticket, reject_ticket
    rec, t = await _load(token)
    if not rec:
        return _closed("gone", {}, None)
    state = _state(rec, t)
    if state != "ok":
        return _closed(state, rec, t)
    if action not in ("approve", "reject"):
        return _page("Not allowed", "<h1 class='bad'>Unknown action</h1>", 400, head=HEAD)
    who = await _name(rec["employee_id"])
    note = (note or "").strip()[:500]
    if action == "reject" and not note:  # the link stays usable
        return _form(token, rec, t, who, "reject", f"A reason is required to reject {t['ticket_id']} — please add a short one.")
    user = await db.users.find_one({"employee_id": rec["employee_id"]}, {"_id": 0, "is_active": 1})
    if not user or user.get("is_active") is False:
        return _page("Not allowed", "<h1 class='bad'>This account is not active</h1><p>Please contact your administrator.</p>", 403, head=HEAD)
    now = datetime.now(timezone.utc)
    if not await db[TOKENS].find_one_and_update({"_id": rec["_id"], "used_at": None}, {"$set": {"used_at": now, "used_ip": _ip(request), "action": action}}):
        return _closed("used", rec, t)
    try:
        res = await (approve_ticket(rec["ticket_id"], approved_by=rec["employee_id"]) if action == "approve" else reject_ticket(rec["ticket_id"], rejected_by=rec["employee_id"], reason=note))
    except HTTPException as e:
        await db[TOKENS].update_one({"_id": rec["_id"]}, {"$set": {"used_at": None, "last_error": str(e.detail)[:200]}})  # nothing changed — give the link back
        return _not_recorded(token, rec, t, str(e.detail))
    except Exception as e:  # noqa: BLE001
        logger.exception("[ticket-decide] %s failed for %s", action, rec["ticket_id"])
        await db[TOKENS].update_one({"_id": rec["_id"]}, {"$set": {"used_at": None, "last_error": str(e)[:200]}})
        return _not_recorded(token, rec, t, "Something went wrong — nothing was changed. Please try again.")
    await db.ticket_activity.insert_one({"log_id": f"LOG-{secrets.token_hex(4).upper()}", "ticket_id": t["ticket_id"], "action": "decided_from_whatsapp", "performed_by": rec["employee_id"],
                                         "performed_by_name": who, "details": f"{'Approved' if action == 'approve' else 'Rejected'} from the WhatsApp one-tap link", "created_at": now})
    tid = html.escape(t["ticket_id"])
    if action == "approve":
        msg = str((res or {}).get("message") or "recorded").removeprefix("Approved — ")
        title, lead = "✓ Approved", f"You approved <b>{tid}</b> — {html.escape(msg[:1].lower() + msg[1:])}."
    else:
        title, lead = "✕ Rejected", f"<b>{tid}</b> was rejected — {html.escape(t.get('created_by_name') or 'the person who raised it')} sees your reason."
    return _page(title, f"<h1 class='{'good' if action == 'approve' else 'bad'}'>{title}</h1><p data-testid='tdecide-done'>{lead}</p>{_app_link(t['ticket_id'])}"
                        f"<p class='muted' style='margin-top:12px'>Recorded at {_hhmm(now)} GST under {html.escape(who)}.</p>", head=HEAD)
