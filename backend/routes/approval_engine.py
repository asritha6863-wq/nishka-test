"""pt.508 — one approval-request engine for every module (helpdesk tickets, leave, duty roster / changes / swaps, punch-ins,
travel lines / Operations Head / expense claims; procurement keeps its own pt.425 links under the same rules).

First ask → WhatsApp ONCE per (item, approver) with one-tap Approve / Reject links valid 24 h + e-mail with Approve / Reject
buttons valid 48 h + in-app bell. Still waiting → e-mail only, every 48 h until decided, 09:00–18:00 UAE, never on Sundays;
each reminder carries fresh 48 h buttons and retires the older e-mail link. No WhatsApp reminders anywhere.
GET /api/approve/{token} only shows the page (link previews never decide); POST decides under the approver's name through the
module's own approve / reject code; Reject needs a short reason. QA test items never reach real people."""
import hashlib
import hmac
import html
import logging
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Optional

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse

from database import db
from routes.procurement_quick_decide import _NEED_NOTE_JS, _hhmm, _ip, _page, _utc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Approvals"])
TOKENS = "approval_links"
REQS = "approval_requests"
WA_HOURS, MAIL_HOURS, REMIND_HOURS = 24, 48, 48
WINDOW = (9, 18)  # UAE, reminders only between 09:00 and 18:00, Mon–Sat
UAE = timedelta(hours=4)
_indexed = False


@dataclass
class Adapter:
    kind: str
    label: str
    load: Callable[[str, str], Awaitable[Optional[dict]]]  # (ref, sub) → the item, or None
    waiting: Callable[[dict, str, str], Awaitable[bool]]  # (item, sub, approver) → still waiting for this approver?
    summary: Callable[[dict, str], Awaitable[dict]]  # → {title, rows: [(k, v)], details, link, test}
    approve: Callable[[dict, str, str], Awaitable[str]]  # → message
    reject: Callable[[dict, str, str, str], Awaitable[str]]  # (item, sub, approver, reason) → message
    head: str = "Nishka One · Approvals"
    on_reminded: Optional[Callable[[dict, str, str], Awaitable[None]]] = None
    remind: bool = True  # pt.517 — False when the module sends its own reminders (supplier payments: every 3 working days)


ADAPTERS: dict = {}


def register(a: Adapter) -> None:
    ADAPTERS[a.kind] = a


def _adapters() -> dict:
    if not ADAPTERS:
        import routes.approval_adapters  # noqa: F401 — registers every module's adapter
    return ADAPTERS


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), ("approval:" + raw).encode(), hashlib.sha256).hexdigest()


def _base() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


def _key(kind: str, ref: str, sub: str, eid: str) -> str:
    return f"{kind}:{ref}:{sub}:{eid}"


async def _ensure_indexes() -> None:
    global _indexed
    if _indexed:
        return
    try:
        await db[TOKENS].create_index("token_hash")
        await db[TOKENS].create_index("purge_at", expireAfterSeconds=0)
        await db[REQS].create_index("key", unique=True)
        await db[REQS].create_index("open")
        _indexed = True
    except Exception as e:  # noqa: BLE001
        logger.warning("[approvals] index setup: %s", e)


async def _link(kind: str, ref: str, sub: str, eid: str, channel: str) -> str:
    """A fresh single-use link for this approver + channel; the older unused one on the same channel is retired."""
    await _ensure_indexes()
    now = _now()
    raw = secrets.token_urlsafe(24)
    q = {"kind": kind, "ref": ref, "sub": sub, "employee_id": eid, "channel": channel, "used_at": None}
    await db[TOKENS].update_many(q, {"$set": {"used_at": now, "superseded": True}})
    exp = now + timedelta(hours=WA_HOURS if channel == "whatsapp" else MAIL_HOURS)
    await db[TOKENS].insert_one({**q, "token_hash": _hash(raw), "created_at": now, "expires_at": exp, "purge_at": exp + timedelta(days=30)})
    return f"{_base()}/api/approve/{raw}"


async def _person(eid: str) -> Optional[dict]:
    from routes.procurement_alerts import _contacts
    rows = await _contacts({"employee_id": str(eid)})
    if not rows:
        return None
    u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "is_test_account": 1}) or {}
    return {**rows[0], "test": bool(u.get("is_test_account"))}


APPROVE_LABEL = {"ticket": "✓ Click here to approve the ticket"}   # pt.595 — like the vendor PO e-mail


def _buttons(link: str, label: str = "✓ Approve") -> str:
    btn = "display:inline-block;padding:11px 22px;border-radius:999px;color:#fff;font-weight:800;text-decoration:none;font-size:14px;margin:0 8px 8px 0"
    return (f"<div style='margin:18px 0 4px'><a href='{link}?a=approve' style='{btn};background:#0F766E' data-testid='mail-approve'>{html.escape(label)}</a>"
            f"<a href='{link}?a=reject' style='{btn};background:#B91C1C' data-testid='mail-reject'>✕ Reject</a></div>"
            f"<p style='margin:0;font-size:12px;color:#6B7280'>No sign-in needed — Approve opens a one-tap confirm, Reject asks for a short reason. Valid {MAIL_HOURS} hours, for you only.</p>")


def _extra_button(extra: Optional[tuple]) -> str:
    """pt.568 — e.g. '✓ Approve all 3 from Dilshana' under the single Approve / Reject."""
    if not extra:
        return ""
    label, link = extra
    return (f"<div style='margin:4px 0 4px'><a href='{link}?a=approve' style='display:inline-block;padding:10px 20px;border-radius:999px;color:#0F766E;font-weight:800;"
            f"text-decoration:none;font-size:13.5px;border:2px solid #0F766E' data-testid='mail-approve-all'>✓✓ {html.escape(label)}</a></div>")


def _mail(head: str, lead: str, s: dict, link: str, note: str = "", extra: Optional[tuple] = None, approve_label: str = "✓ Approve") -> str:
    rows = "".join(f"<tr><td style='padding:6px 10px;color:#64748b;vertical-align:top;white-space:nowrap'>{html.escape(str(k))}</td><td style='padding:6px 10px;color:#1E293B'>{html.escape(str(v)).replace(chr(10), '<br>')}</td></tr>"
                   for k, v in s.get("rows") or [] if v not in (None, ""))
    det = (s.get("details") or "").strip()
    return ("<div style='font-family:Segoe UI,Arial,sans-serif;max-width:640px'>"
            + (f"<p style='color:#B45309;font-weight:700;margin:0 0 8px'>{html.escape(note)}</p>" if note else "")
            + f"<h2 style='color:#C04365;margin:0 0 6px'>{html.escape(head)}</h2><p style='color:#334155;margin:0 0 12px'>{html.escape(lead)}</p>"
            + f"<table style='border-collapse:collapse;width:100%;background:#fff;border:1px solid #E2E8F0'>{rows}</table>"
            + (f"<p style='color:#334155;font-size:13px;margin:10px 0 0'>{html.escape(det[:600])}</p>" if det else "")
            + _buttons(link, approve_label) + _extra_button(extra)
            + (f"<p style='margin:14px 0 0;font-size:13px'><a href='{html.escape(s['link'])}' style='color:#C04365;font-weight:700'>Open in the app</a></p>" if s.get("link") else "")
            + "<p style='color:#94A3B8;font-size:12px;margin-top:14px'>Nishka One</p></div>")


async def _send_mail(p: dict, subject: str, body: str) -> str:
    if not p.get("email"):
        return "no email"
    try:
        from routes.email_service import send_email
        r = await send_email([p["email"]], subject, body)
        return "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
    except Exception as e:  # noqa: BLE001
        return f"failed: {e}"


async def request(kind: str, ref: str, approver_id: str, *, head: str, lead: str, notif_type: str, reference_type: str, reference_id: str,
                  sub: str = "", whatsapp: bool = True, email: bool = True, extra: Optional[dict] = None, resend: bool = False) -> dict:
    """Ask `approver_id` to decide. WhatsApp only on the very first ask of this (item, approver); e-mail + bell every ask.
    pt.568 — `extra` {kind, ref, label}: a second one-tap link (e.g. approve every ticket this requester has waiting for you);
    `resend` — a fresh WhatsApp link even after the first one (owner asked to send it again)."""
    a = _adapters()[kind]
    eid, ref, sub = str(approver_id), str(ref), str(sub or "")
    item = await a.load(ref, sub)
    p = await _person(eid) if item else None
    if not p:
        return {"employee_id": eid, "skipped": "no item / no active approver"}
    s = await a.summary(item, sub)
    if s.get("test") and not p["test"]:
        return {"employee_id": eid, "skipped": "QA item — real people are never contacted"}
    key, now = _key(kind, ref, sub, eid), _now()
    prev = await db[REQS].find_one({"key": key}, {"_id": 0, "wa_at": 1, "first_at": 1}) or {}
    row = {"employee_id": eid, "name": p.get("name"), "whatsapp": None, "email": None}
    if whatsapp and (resend or not prev.get("wa_at")):
        if p.get("mobile"):
            from routes.wa_links import one_tap_on_whatsapp, PORTAL_TAIL
            if await one_tap_on_whatsapp(eid):   # pt.547 — management: ONE short link → page with the details + Approve / Reject
                wa = f"{head} | {lead} | Approve or reject: {await _link(kind, ref, sub, eid, 'whatsapp')}"
                if extra:
                    wa += f" | {extra['label']}: {await _link(extra['kind'], extra['ref'], '', eid, 'whatsapp')}"
            else:                                 # everyone else: the alert only, no link (their e-mail keeps the buttons)
                wa = f"{head} | {lead} | {PORTAL_TAIL}"
            try:
                from routes.whatsapp_service import send_whatsapp_text
                r = await send_whatsapp_text(p["mobile"], wa.replace("\n", " "), context={"module": "routes.approval_engine", "kind": notif_type, "employee_id": eid, "ref": ref,
                                                                                                    "ticket_id": reference_id if reference_type == "ticket" else None})
                row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            except Exception as e:  # noqa: BLE001
                row["whatsapp"] = f"failed: {e}"
        else:
            row["whatsapp"] = "no mobile"
    elif prev.get("wa_at"):
        row["whatsapp"] = "already sent once"
    if email:
        xl = (extra["label"], await _link(extra["kind"], extra["ref"], "", eid, "email")) if extra else None
        row["email"] = await _send_mail(p, f"[Nishka One] {head}", _mail(head, lead, s, await _link(kind, ref, sub, eid, "email"), extra=xl, approve_label=APPROVE_LABEL.get(kind, "✓ Approve")))
    bell = "sent"
    try:
        from helpers.notifications import create_notification
        await create_notification(title=head[:80], message=lead[:240], notification_type=notif_type, recipient_employee_id=eid, reference_type=reference_type, reference_id=reference_id)
    except Exception as e:  # noqa: BLE001
        bell = f"failed: {e}"
        logger.warning("[approvals] in-app for %s failed: %s", eid, e)
    upd = {"kind": kind, "ref": ref, "sub": sub, "employee_id": eid, "head": head, "lead": lead, "notif_type": notif_type, "open": True, "asked_at": now,
           "email_at": now if email else None, "mail": bool(email), "last": row}
    if row["whatsapp"] not in (None, "already sent once"):
        upd["wa_at"] = now
    entry = {"at": now, "why": "resend" if resend else "again" if prev.get("first_at") else "first", "whatsapp": row["whatsapp"], "email": row["email"], "bell": bell}   # pt.625 — what went, each time
    await db[REQS].update_one({"key": key}, {"$set": upd, "$setOnInsert": {"key": key, "first_at": now, "reminders": 0}, "$push": {"log": {"$each": [entry], "$slice": -30}}}, upsert=True)
    return row


def _in_window(now: datetime) -> bool:
    u = now + UAE
    return u.weekday() != 6 and WINDOW[0] <= u.hour < WINDOW[1]


async def run_reminders(force: bool = False, dry_run: bool = False) -> dict:
    """Hourly: anything still waiting 48 h after the last e-mail → a fresh e-mail (only 09:00–18:00 UAE, Mon–Sat)."""
    now = _now()
    if not force and not _in_window(now):
        return {"skipped": "outside 09:00–18:00 UAE / Sunday", "sent": 0}
    ads, out, sent, closed = _adapters(), [], 0, 0
    async for r in db[REQS].find({"open": True}, {"_id": 0}):
        a = ads.get(r["kind"])
        item = await a.load(r["ref"], r["sub"]) if a else None
        if not item or not await a.waiting(item, r["sub"], r["employee_id"]):
            closed += 1
            if not dry_run:
                await db[REQS].update_one({"key": r["key"]}, {"$set": {"open": False, "closed_at": now}})
            continue
        if not a.remind or r.get("mail") is False:   # pt.595 — asked without e-mail → no e-mail reminders either
            continue
        last = _utc(r.get("email_at") or r.get("asked_at") or r.get("first_at"))
        if now - last < timedelta(hours=REMIND_HOURS):
            continue
        n = int(r.get("reminders") or 0) + 1
        if dry_run:
            out.append({"key": r["key"], "employee_id": r["employee_id"], "reminder": n})
            continue
        p = await _person(r["employee_id"])
        s = await a.summary(item, r["sub"])
        waited = int((now - _utc(r.get("first_at") or last)).total_seconds() // 3600)
        note = f"Reminder #{n} — waiting for your decision for {waited} hours"
        res = await _send_mail(p, f"[Nishka One] ⏳ Reminder · {r['head']}", _mail(r["head"], r["lead"], s, await _link(r["kind"], r["ref"], r["sub"], r["employee_id"], "email"), note,
                                                                                  approve_label=APPROVE_LABEL.get(r["kind"], "✓ Approve"))) if p else "no active approver"
        await db[REQS].update_one({"key": r["key"]}, {"$set": {"email_at": now, "last_reminder": {"at": now, "email": res}}, "$inc": {"reminders": 1},
                                                      "$push": {"log": {"$each": [{"at": now, "why": "reminder", "n": n, "email": res}], "$slice": -30}}})
        if a.on_reminded:
            try:
                await a.on_reminded(item, r["sub"], r["employee_id"])
            except Exception as e:  # noqa: BLE001
                logger.warning("[approvals] on_reminded %s: %s", r["key"], e)
        out.append({"key": r["key"], "employee_id": r["employee_id"], "reminder": n, "email": res})
        sent += 1
    return {"sent": sent, "closed": closed, "dry_run": dry_run, "results": out}


# ───────────────────────── the one-tap page ─────────────────────────
def _rel(raw: str) -> str:
    return f"/api/approve/{raw}"


def _app(s: dict) -> str:
    return f"<a class='alt' href='{html.escape(s['link'])}' data-testid='approve-app'>Open in the app</a>" if s.get("link") else ""


async def _load(token: str) -> tuple:
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    a = _adapters().get(rec["kind"]) if rec else None
    item = await a.load(rec["ref"], rec["sub"]) if a else None
    return rec, a, item


async def _state(rec: dict, a: Adapter, item: Optional[dict]) -> str:
    if not item:
        return "gone"
    if rec.get("used_at"):
        return "superseded" if rec.get("superseded") else "used"
    if _now() > _utc(rec["expires_at"]):
        return "expired"
    if not await a.waiting(item, rec["sub"], rec["employee_id"]):
        return "moved"
    return "ok"


def _fail(token: str, rec: Optional[dict], a: Optional[Adapter], s: dict, state: str, detail: str = "") -> None:
    """pt.560 — failed link → Javeed + admins (helpers/link_alerts). Re-opening a link already decided from is not a failure."""
    if state == "used" and (rec or {}).get("action"):
        return
    from helpers import link_alerts
    link_alerts.report(token_hash=(rec or {}).get("token_hash") or (_hash(token) if token else ""), area=a.label if a else "approval", title=s.get("title") or "",
                       state=state, detail=detail, employee_id=(rec or {}).get("employee_id") or "", channel=(rec or {}).get("channel") or "", link=s.get("link") or "")


async def _closed(state: str, rec: Optional[dict], a: Optional[Adapter], item: Optional[dict], token: str = "") -> HTMLResponse:
    s = await a.summary(item, rec["sub"]) if a and item else {}
    _fail(token, rec, a, s, state)
    title = s.get("title") or "this request"
    hrs = WA_HOURS if (rec or {}).get("channel") == "whatsapp" else MAIL_HOURS
    msg = {"used": ("✓ Already recorded", f"You already decided on {title} from this link."),
           "superseded": ("This link was replaced", f"A newer message about {title} has a fresh link — please use that one or open the app."),
           "expired": ("This link has expired", f"One-tap links last {hrs} hours. Open {title} in the app to decide — a reminder e-mail with fresh buttons follows if it is still waiting."),
           "moved": ("Nothing to decide", f"{title} is no longer waiting for you — it was already decided or moved on.")}.get(state, ("This link is not valid", "It may have expired. Open the Nishka One app to decide."))
    return _page(msg[0], f"<h1>{msg[0]}</h1><p data-testid='approve-closed'>{html.escape(msg[1])}</p>{_app(s)}", 404 if state == "gone" else 410, head=(a.head if a else "Nishka One · Approvals"))


async def _who(eid: str) -> str:
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1}) or {}
    return u.get("name") or eid


def _form(token: str, rec: dict, a: Adapter, s: dict, who: str, mode: str = "", error: str = "", note: str = "") -> HTMLResponse:
    dl = "".join(f"<dt>{html.escape(str(k))}</dt><dd>{html.escape(str(v))}</dd>" for k, v in s.get("rows") or [] if v not in (None, ""))
    det = (s.get("details") or "").strip()
    err = f"<div class='note' style='border-left-color:#B91C1C;background:#FEF2F2' data-testid='approve-error'>{html.escape(error)}</div>" if error else ""
    head = (f"<h1>{'Reject' if mode == 'reject' else 'Approve or reject'} {html.escape(s.get('title') or '')}?</h1><dl>{dl}</dl>"
            + (f"<div class='note'>{html.escape(det[:600])}{'…' if len(det) > 600 else ''}</div>" if det else "")
            + f"<p class='muted'>Deciding as <b>{html.escape(who)}</b> · this link works once and expires {_hhmm(rec['expires_at'])} GST.</p>{err}")
    act = html.escape(_rel(token))
    if mode == "reject":
        need = "<p id='decide-need-note' class='bad' style='display:none;font-size:13px;font-weight:700' data-testid='approve-need-note'>Please type a short reason first.</p>"
        form = (f"<form method='post' action='{act}' data-testid='approve-form'><div class='lbl'>Reason for rejecting (required — the requester sees it)</div>"
                f"<textarea name='note' autofocus placeholder='e.g. Not needed / please re-check the dates' data-testid='approve-note'>{html.escape(note)}</textarea>{need}"
                f"<button class='rej' name='action' value='reject' data-need-note='1' data-testid='approve-reject'>✕ Reject with this reason</button></form>"
                f"<a class='alt' href='{act}?a=approve' data-testid='approve-switch-approve'>Approve instead</a>")
    else:
        form = (f"<form method='post' action='{act}' data-testid='approve-form'><button class='ok' name='action' value='approve' data-testid='approve-approve'>✓ Approve</button></form>"
                f"<a class='alt' style='color:#B91C1C' href='{act}?a=reject' data-testid='approve-switch-reject'>✕ Reject instead</a>")
    return _page(f"{'Reject' if mode == 'reject' else 'Approve'} · {s.get('title') or ''}", head + form + _app(s) + _NEED_NOTE_JS, 400 if error else 200, head=a.head)


@router.get("/approve/{token}", response_class=HTMLResponse)
async def approve_page(token: str, a: str = ""):
    rec, ad, item = await _load(token)
    if not rec:
        return await _closed("gone", None, None, None, token)
    state = await _state(rec, ad, item)
    if state != "ok":
        return await _closed(state, rec, ad, item)
    return _form(token, rec, ad, await ad.summary(item, rec["sub"]), await _who(rec["employee_id"]), "reject" if a == "reject" else "")


@router.post("/approve/{token}", response_class=HTMLResponse)
async def approve_decide(token: str, request: Request, action: str = Form(...), note: str = Form("")):
    rec, ad, item = await _load(token)
    if not rec:
        return await _closed("gone", None, None, None, token)
    state = await _state(rec, ad, item)
    if state != "ok":
        return await _closed(state, rec, ad, item)
    s = await ad.summary(item, rec["sub"])
    if action not in ("approve", "reject"):
        return _page("Not allowed", "<h1 class='bad'>Unknown action</h1>", 400, head=ad.head)
    who, eid = await _who(rec["employee_id"]), rec["employee_id"]
    note = (note or "").strip()[:500]
    if action == "reject" and len(note) < 3:  # the link stays usable
        return _form(token, rec, ad, s, who, "reject", "A short reason is required to reject — please add one.", note)
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "is_active": 1})
    if not u or u.get("is_active") is False:
        _fail(token, rec, ad, s, "inactive")
        return _page("Not allowed", "<h1 class='bad'>This account is not active</h1><p>Please contact your administrator.</p>", 403, head=ad.head)
    now = _now()
    if not await db[TOKENS].find_one_and_update({"_id": rec["_id"], "used_at": None}, {"$set": {"used_at": now, "used_ip": _ip(request), "action": action}}):
        return await _closed("used", rec, ad, item)
    try:
        msg = await (ad.approve(item, rec["sub"], eid) if action == "approve" else ad.reject(item, rec["sub"], eid, note))
    except Exception as e:  # noqa: BLE001 — nothing changed: give the link back
        detail = str(getattr(e, "detail", "") or "") or "Something went wrong — nothing was changed. Please try again."
        if not isinstance(e, HTTPException):
            logger.exception("[approvals] %s %s failed", action, rec["kind"])
        await db[TOKENS].update_one({"_id": rec["_id"]}, {"$set": {"used_at": None, "last_error": detail[:200]}})
        _fail(token, rec, ad, s, "error", detail[:200])
        back = f"<a class='alt' href='{html.escape(_rel(token))}' data-testid='approve-retry'>← Back and try again</a>"
        return _page("Could not record", f"<h1 class='bad'>Could not record your decision</h1><p data-testid='approve-error'>{html.escape(detail)}</p>{back}{_app(s)}", 400, head=ad.head)
    await db[TOKENS].update_many({"kind": rec["kind"], "ref": rec["ref"], "sub": rec["sub"], "employee_id": eid, "used_at": None}, {"$set": {"used_at": now, "superseded": True}})
    await db[REQS].update_one({"key": _key(rec["kind"], rec["ref"], rec["sub"], eid)}, {"$set": {"open": False, "closed_at": now, "decided": {"action": action, "via": rec["channel"], "at": now}}})
    title = "✓ Approved" if action == "approve" else "✕ Rejected"
    return _page(title, f"<h1 class='{'good' if action == 'approve' else 'bad'}'>{title}</h1><p data-testid='approve-done'>{html.escape(msg or 'Recorded.')}</p>{_app(s)}"
                        f"<p class='muted' style='margin-top:12px'>Recorded at {_hhmm(now)} GST under {html.escape(who)}.</p>", head=ad.head)


@router.post("/approvals/reminders/run-now")
async def reminders_run_now(request: Request, body: dict):
    from helpers.session_auth import actor_rank, current_actor
    actor = dict(current_actor(request) or {})
    if actor_rank(actor) < 1000 and str(actor.get("employee_id") or "") != "007":
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_reminders(force=True, dry_run=bool((body or {}).get("dry_run")))
