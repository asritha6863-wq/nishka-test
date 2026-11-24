"""pt.593 — The store confirms a finished ticket from e-mail. When IT finishes, the store mailbox gets a bold "please confirm" mail (copy: the
store head) with ONE button → a page with 1–5 stars (required) that closes the ticket, or "Not fixed" (reason) that sends it back to IT.
No reply after remind_hours → reminder to the store + head with Javeed copied; after javeed_hours → Javeed only. Links are hashed,
7 days, and die as soon as the ticket is no longer waiting for the store. HO / stores without a mailbox → the person who raised it."""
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
from routes.procurement_quick_decide import _hhmm, _ip, _page

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ticket-confirm", tags=["Ticket store confirmation"])
SETTINGS, TOKENS = "ticket_confirm_mail_settings", "ticket_confirm_tokens"
HEAD, DAYS = "Nishka One · Helpdesk", 7
RESEND_GAP_MIN = 10
WAITING = ("pending_confirmation", "resolved")
# owner's list (24/11/2026) — typed as @nishkajewelry.com, which has no mailbox (no MX record); the company mailboxes are @nishkajewellery.com
DEFAULT_EMAILS = {"KARAMA": "karama@nishkajewellery.com", "BARSHA": "barsha@nishkajewellery.com", "HAMDAN": "hamdan@nishkajewellery.com",
                  "MUSAFFAH": "mussaffa@nishkajewellery.com", "AL QUOZ": "alquoz@nishkajewellery.com", "MEENA BAZAR": "meenabazaar@nishkajewellery.com",
                  "SAFARI MALL": "safarimall@nishkajewellery.com"}
DEFAULTS = {"enabled": True, "store_emails": DEFAULT_EMAILS, "head_emails": {}, "remind_hours": 24, "javeed_hours": 48, "javeed_id": "007"}   # head_emails: only when the head's employee record has none
STARS = {1: "Poor", 2: "Below par", 3: "OK", 4: "Good", 5: "Excellent"}
_indexed = False


def _hash(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), ("tconfirm:" + raw).encode(), hashlib.sha256).hexdigest()


def _base() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


def _utc(dt) -> Optional[datetime]:
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except ValueError:
            return None
    if not isinstance(dt, datetime):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def get_settings() -> dict:
    doc = await db[SETTINGS].find_one({"key": "main"}, {"_id": 0}) or {}
    return {**DEFAULTS, **{k: doc[k] for k in DEFAULTS if k in doc}, "meta": {k: doc.get(k) for k in ("updated_at", "updated_by", "updated_by_name")}}


async def _user(eid: str) -> dict:
    u = (await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "employee_id": 1, "name": 1, "email": 1, "work_email": 1, "is_active": 1, "is_test_account": 1}) or {}) if eid else {}
    if u and not u.get("email"):
        u["email"] = u.get("work_email") or ""   # official mailbox only — never the personal one (owner, 24/11/2026)
    return u


async def recipients(t: dict, s: dict) -> dict:
    """To: the store mailbox (else the person who raised it) · Cc: the store director (store head) + the store manager, official e-mails only (not for HO)."""
    store = str(t.get("store_id") or "").upper()
    mailbox = str((s.get("store_emails") or {}).get(store) or "").strip()
    raiser = await _user(t.get("created_by"))
    to = [{"kind": "store", "email": mailbox, "name": f"{t.get('store_name') or store} store"}] if mailbox else \
         [{"kind": "requester", "email": raiser.get("email") or "", "name": raiser.get("name") or t.get("created_by_name") or "", "employee_id": raiser.get("employee_id")}]
    cc = []
    if store and store != "HO":
        b = await db.branches.find_one({"branch_id": store}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
        for role, eid in (("head", b.get("director_id")), ("manager", b.get("manager_id"))):
            p = await _user(eid)
            mail = str(((s.get("head_emails") or {}).get(store) if role == "head" else "") or p.get("email") or "").strip()
            if mail and p.get("is_active") is not False and mail.lower() not in {r["email"].lower() for r in to + cc}:
                cc.append({"kind": role, "email": mail, "name": p.get("name") or "", "employee_id": p.get("employee_id") or ""})
    return {"to": [r for r in to if r["email"]], "cc": cc, "qa": bool(raiser.get("is_test_account"))}


async def _mint(t: dict, kind: str, employee_id: str = "", email: str = "") -> str:
    global _indexed
    raw, now = secrets.token_urlsafe(24), datetime.now(timezone.utc)
    exp = now + timedelta(days=DAYS)
    await db[TOKENS].insert_one({"token_hash": _hash(raw), "ticket_id": t["ticket_id"], "kind": kind, "employee_id": employee_id, "email": email,
                                 "resolved_at": t.get("resolved_at"), "created_at": now, "expires_at": exp, "purge_at": exp + timedelta(days=30), "used_at": None})
    if not _indexed:
        try:
            await db[TOKENS].create_index("purge_at", expireAfterSeconds=0)
            await db[TOKENS].create_index("token_hash")
            _indexed = True
        except Exception:  # noqa: BLE001
            pass
    return f"{_base()}/api/ticket-confirm/link/{raw}"


def _rows(t: dict) -> list:
    from helpers.ticket_what import ticket_what
    pm = t.get("payment_correction") or {}
    what = ticket_what(t)
    rows = [("Ticket", t.get("ticket_id")), ("Store", t.get("store_name") or t.get("store_id")), ("Request", what or t.get("type_name")), ("Title", t.get("title")),
            ("Raised by", t.get("created_by_name")),
            ("Invoice", f"{pm.get('invoice_no')} · AED {float(pm.get('amount') or 0):,.2f} · {pm.get('wrong_mode')} → {pm.get('correct_mode')}" if pm.get("invoice_no") else None),
            ("What IT did", t.get("resolution_notes")), ("Done by", t.get("resolved_by_name") or t.get("assigned_to_name")),
            ("Done on", _hhmm(t["resolved_at"]) + " GST" if _utc(t.get("resolved_at")) else None)]
    return [(k, v) for k, v in rows if v]


def _photos_html(src_before: str, src_after: str) -> str:
    cell = "<td style='width:50%;padding:4px;vertical-align:top;text-align:center'><div style='font-size:12px;font-weight:800;letter-spacing:.08em;color:{c};margin-bottom:4px'>{l}</div><img src='{s}' alt='{l}' style='width:100%;max-width:280px;border:1px solid #E5E7EB;border-radius:8px'></td>"
    return ("<table style='width:100%;border-collapse:collapse;margin:0 0 16px'><tr>" + cell.format(c="#B45309", l="BEFORE", s=html.escape(src_before))
            + cell.format(c="#047857", l="AFTER", s=html.escape(src_after)) + "</tr></table>")


def _mail_html(t: dict, link: str, stage: str, closes: str, waited: int, photos: bool = False) -> str:
    rows = "".join(f"<tr><td style='padding:6px 10px;color:#6B7280;font-size:13px;white-space:nowrap;vertical-align:top'>{html.escape(k)}</td>"
                   f"<td style='padding:6px 10px;font-size:14px;font-weight:600;color:#111827'>{html.escape(str(v))}</td></tr>" for k, v in _rows(t))
    tid = html.escape(t["ticket_id"])
    if stage == "javeed":
        top = (f"<p style='font-size:15px;margin:0 0 8px'><b>Mr. Javeed</b>, the store has <b>not confirmed</b> this ticket for <b>{waited} hours</b>.</p>"
               f"<p style='font-size:14px;margin:0 0 14px'>You can confirm and rate it on the store's behalf, or ask the store to reply. It closes automatically on <b>{html.escape(closes)}</b> if nobody replies.</p>")
        btn = "CONFIRM ON THE STORE'S BEHALF"
    else:
        lead = "REMINDER — " if stage in ("remind", "resend") else ""
        top = (f"<p style='font-size:22px;font-weight:900;color:#B91C1C;margin:0 0 10px;letter-spacing:.01em'>{lead}PLEASE CONFIRM THIS TICKET IS FIXED</p>"
               f"<p style='font-size:15px;margin:0 0 6px'><b>Store team and store head:</b> IT has finished the work below. <b>Please check it and press the button.</b></p>"
               f"<p style='font-size:14px;margin:0 0 14px'>Pressing <b>Confirm</b> closes the ticket — choose 1 to 5 stars for the work. "
               f"Not fixed? Use the same button and choose <b>“Not fixed”</b>. If nobody replies, it closes automatically on <b>{html.escape(closes)}</b>.</p>")
        btn = "✓ CONFIRM &amp; RATE"
    return (f"<div style='font-family:Segoe UI,Arial,sans-serif;max-width:620px;margin:auto;color:#1F2937'>"
            f"<div style='background:#C04365;color:#fff;padding:12px 18px;font-size:12px;letter-spacing:.14em;font-weight:700;text-transform:uppercase'>Nishka One · Helpdesk · {tid}</div>"
            f"<div style='padding:20px 18px;border:1px solid #F3C3D0;border-top:0'>{top}"
            f"<table style='border-collapse:collapse;width:100%;background:#FDF2F5;border-radius:10px;margin-bottom:18px'>{rows}</table>"
            f"{_photos_html('cid:fix-before', 'cid:fix-after') if photos else ''}"
            f"<a href='{html.escape(link)}' style='display:block;text-align:center;background:#0F766E;color:#fff;text-decoration:none;font-weight:900;font-size:20px;padding:18px;border-radius:999px;letter-spacing:.03em'>{btn}</a>"
            f"<p style='font-size:12px;color:#6B7280;margin-top:14px'>The button works for {DAYS} days without signing in. You can also confirm inside the Nishka One app.</p></div></div>")


async def send_confirm_mail(ticket_id: str, stage: str, waited: float = 0.0, by: str = "system", by_name: str = "Nishka One") -> dict:
    """stage: first (IT finished) · remind (Javeed copied) · javeed (Javeed only). Claims the stage first so a mail never goes twice."""
    from routes.email_service import send_email
    s = await get_settings()
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0, "setup_checklist": 0})
    if not s["enabled"] or not t or t.get("status") not in WAITING or t.get("setup_for_pr"):
        return {"sent": False, "reason": "not waiting for the store"}
    now = datetime.now(timezone.utc)
    if stage == "resend":   # IT / admin presses "Resend" — 10 minutes apart, never touches the 24 h / 48 h steps
        q, claim = {"ticket_id": ticket_id, "$or": [{"confirm_mail_resent_at": None}, {"confirm_mail_resent_at": {"$lt": (now - timedelta(minutes=RESEND_GAP_MIN)).isoformat()}}]}, {"confirm_mail_resent_at": now.isoformat()}
    elif stage == "first":
        q, claim = {"ticket_id": ticket_id}, {"confirm_mail_stages": {"first": now.isoformat()}}
    else:
        q, claim = {"ticket_id": ticket_id, f"confirm_mail_stages.{stage}": {"$exists": False}}, {f"confirm_mail_stages.{stage}": now.isoformat()}
    if not await db.tickets.find_one_and_update(q, {"$set": claim}):
        return {"sent": False, "reason": f"sent less than {RESEND_GAP_MIN} minutes ago" if stage == "resend" else "already sent"}
    who = await recipients(t, s)
    jav = await _user(s["javeed_id"])
    if stage == "javeed":
        to, cc = [{"kind": "javeed", "email": jav.get("email") or "", "name": jav.get("name") or "Javeed", "employee_id": s["javeed_id"]}], []
        link = await _mint(t, "javeed", s["javeed_id"], jav.get("email") or "")
    else:
        to, cc = who["to"], list(who["cc"])
        if stage == "remind" and jav.get("email") and jav["email"].lower() not in {r["email"].lower() for r in to + cc}:
            cc.append({"kind": "javeed", "email": jav["email"], "name": jav.get("name") or "Javeed", "employee_id": s["javeed_id"]})
        first = to[0] if to else {}
        link = await _mint(t, first.get("kind") or "store", first.get("employee_id") or "", first.get("email") or "")
    since = _utc(t.get("resolved_at")) or now
    from routes.ticket_escalation import engine_settings
    closes = _hhmm(since + timedelta(days=int((await engine_settings()).get("confirm_auto_close_days") or 3)))
    test = "[TEST] " if t.get("is_test") else ""
    store = t.get("store_name") or t.get("store_id") or ""
    subject = {"first": f"{test}ACTION NEEDED · Please confirm {ticket_id} is fixed · {store}",
               "resend": f"{test}RESENT · Please confirm {ticket_id} is fixed · {store}",
               "remind": f"{test}REMINDER · Please confirm {ticket_id} is fixed · {store} (waiting {int(waited)} h)",
               "javeed": f"{test}No store reply for {int(waited)} h · {ticket_id} · {store} — please confirm or follow up"}[stage]
    if not to:
        res = {"success": False, "reason": "no e-mail address"}
    elif who["qa"]:   # a QA test account's ticket never mails a real store / head / Javeed
        res = {"success": False, "skipped": "QA ticket"}
    else:
        try:
            photos = await fix_photo_bytes(t)
            res = await send_email([r["email"] for r in to], subject, _mail_html(t, link, stage, closes, int(waited), photos=bool(photos)), cc=[r["email"] for r in cc] or None,
                                   inline_images=photos or None)
        except Exception as e:  # noqa: BLE001
            res = {"success": False, "error": str(e)[:200]}
    status = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else f"not sent: {res.get('skipped') or res.get('reason') or res.get('error') or 'unknown'}"
    entry = {"stage": stage, "at": now.isoformat(), "to": [r["email"] for r in to], "cc": [r["email"] for r in cc], "status": status}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$push": {"confirm_mails": {"$each": [entry], "$slice": -20}}})
    label = {"first": "Confirmation e-mail", "resend": "Confirmation e-mail re-sent", "remind": "Confirmation reminder e-mail (Javeed copied)", "javeed": "No-reply e-mail to Javeed"}[stage]
    await db.ticket_activity.insert_one({"log_id": f"LOG-{secrets.token_hex(4).upper()}", "ticket_id": ticket_id, "action": f"confirm_mail_{stage}", "performed_by": by, "performed_by_name": by_name,
                                         "details": f"{label} → {', '.join(entry['to']) or 'nobody'}" + (f" · copy {', '.join(entry['cc'])}" if entry["cc"] else "") + f" · {status}", "created_at": now})
    return {**entry, "sent": status == "sent", "link": link}


async def fix_photo_bytes(t: dict) -> list:
    """[(cid, bytes, subtype)] for the BEFORE / AFTER screenshots IT attached when finishing (pt.594)."""
    from starlette.concurrency import run_in_threadpool
    from helpers.object_storage import get_object
    full = await db.tickets.find_one({"ticket_id": t["ticket_id"]}, {"_id": 0, "attachments": 1, "fix_photos": 1}) or {}
    fp, files = full.get("fix_photos") or {}, {a.get("attachment_id"): a for a in full.get("attachments") or []}
    out = []
    for which in ("before", "after"):
        a = files.get(((fp.get(which) or {}).get("attachment_id")) or "")
        got = await run_in_threadpool(get_object, a["storage_path"]) if a and a.get("storage_path") else None
        if not got:
            return []
        out.append((f"fix-{which}", got[0], str(a.get("content_type") or "image/png").split("/")[-1].replace("jpg", "jpeg")))
    return out


async def mail_followups(t: dict, waited: float) -> Optional[dict]:
    """Hourly (from the confirmation-nudge job): the one stage that is due now — remind after remind_hours, Javeed after javeed_hours."""
    s = await get_settings()
    if not s["enabled"] or t.get("setup_for_pr"):
        return None
    done = t.get("confirm_mail_stages") or {}
    if waited >= float(s["javeed_hours"]):
        stage = None if "javeed" in done else "javeed"
    elif waited >= float(s["remind_hours"]):
        stage = None if "remind" in done else "remind"
    else:
        stage = None if "first" in done else "first"   # tickets that were already waiting when this started
    return await send_confirm_mail(t["ticket_id"], stage, waited) if stage else None


# ───────────────────────── the page behind the button ─────────────────────────
async def _load(token: str) -> tuple:
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    t = await db.tickets.find_one({"ticket_id": rec["ticket_id"]}, {"_id": 0, "attachments": 0, "setup_checklist": 0}) if rec else None
    return rec, t


def _state(rec: Optional[dict], t: Optional[dict]) -> str:
    if not rec or not t:
        return "gone"
    if datetime.now(timezone.utc) > _utc(rec["expires_at"]):
        return "expired"
    if t.get("status") not in WAITING:
        return "closed" if t.get("status") == "closed" else "moved"
    if _utc(rec.get("resolved_at")) and _utc(t.get("resolved_at")) and abs((_utc(t["resolved_at"]) - _utc(rec["resolved_at"])).total_seconds()) > 1:
        return "old"   # IT finished it again after a 'Not fixed' — the newer e-mail has the live button
    return "ok"


def _app_link(tid: str) -> str:
    from routes.ticket_escalation import ticket_link
    return f"<a class='alt' href='{html.escape(ticket_link(tid))}' data-testid='tconfirm-app'>Open the ticket in the Nishka One app</a>"


def _closed(state: str, rec: Optional[dict], t: Optional[dict]) -> HTMLResponse:
    tid = html.escape((t or {}).get("ticket_id") or "")
    if state == "closed":
        stars = t.get("store_rating")
        by = t.get("store_confirmed_by_name") or ("the timeout" if t.get("confirm_mode") == "timeout" else "the store")
        body = (f"<h1 class='good'>✓ Already confirmed</h1><p data-testid='tconfirm-closed'><b>{tid}</b> was closed by {html.escape(str(by))}"
                f"{' on ' + _hhmm(t['closed_at']) + ' GST' if _utc(t.get('closed_at')) else ''}{f' · rated {int(stars)}/5' if isinstance(stars, (int, float)) else ''}. Nothing more to do.</p>")
    else:
        msg = {"moved": ("Back with IT", f"<b>{tid}</b> is being worked on again — you will get a new e-mail when IT finishes."),
               "old": ("This e-mail is out of date", f"IT finished <b>{tid}</b> again — please use the button in the newest e-mail."),
               "expired": ("This link has expired", f"Buttons work {DAYS} days. Open <b>{tid}</b> in the app to confirm.")}.get(state, ("This link is not valid", "Please use the button in the e-mail, or open Helpdesk in the Nishka One app."))
        body = f"<h1>{msg[0]}</h1><p data-testid='tconfirm-closed'>{msg[1]}</p>"
    return _page("Ticket confirmation", body + (_app_link(t["ticket_id"]) if t else ""), 404 if state == "gone" else 200 if state == "closed" else 410, head=HEAD)


_STAR_CSS = ("<style>.stars{display:flex;flex-direction:row-reverse;justify-content:center;gap:6px;margin:8px 0 4px}.stars input{display:none}"
             ".stars label{font-size:40px;color:#D1D5DB;cursor:pointer;line-height:1}.stars input:checked~label,.stars label:hover,.stars label:hover~label{color:#F59E0B}"
             "input[type=text]{width:100%;box-sizing:border-box;border:1px solid #E5E7EB;border-radius:10px;padding:10px;font:inherit;font-size:14px;margin:6px 0 4px}</style>")


async def _who(rec: dict) -> str:
    if rec.get("employee_id"):
        return (await _user(rec["employee_id"])).get("name") or rec["employee_id"]
    return ""


def _form(token: str, rec: dict, t: dict, who: str, mode: str = "", error: str = "", note: str = "", name: str = "", rating: int = 0) -> HTMLResponse:
    dl = "".join(f"<dt>{html.escape(k)}</dt><dd>{html.escape(str(v))}</dd>" for k, v in _rows(t))
    err = f"<div class='note' style='border-left-color:#B91C1C;background:#FEF2F2' data-testid='tconfirm-error'>{html.escape(error)}</div>" if error else ""
    action = html.escape(f"/api/ticket-confirm/link/{token}")
    name_box = ("" if who else f"<div class='lbl'>Your name (required)</div><input type='text' name='name' maxlength='80' value='{html.escape(name)}' placeholder='e.g. Arjun' data-testid='tconfirm-name'>")
    as_who = f"<p class='muted'>Confirming as <b>{html.escape(who)}</b>{' on the store’s behalf' if rec.get('kind') == 'javeed' else ''}.</p>" if who else ""
    pics = _photos_html(f"/api/ticket-confirm/link/{token}/photo/before", f"/api/ticket-confirm/link/{token}/photo/after") if (t.get("fix_photos") or {}).get("after") else ""
    head = f"<h1>Is {html.escape(t['ticket_id'])} fixed?</h1><dl>{dl}</dl>{pics}{err}"
    if mode == "notfixed":
        form = (f"<form method='post' action='{action}' data-testid='tconfirm-form'>{as_who}{name_box}<div class='lbl'>What is still wrong? (required — IT sees it)</div>"
                f"<textarea name='note' autofocus placeholder='e.g. the card machine name still shows ADCB' data-testid='tconfirm-note'>{html.escape(note)}</textarea>"
                f"<button class='rej' name='action' value='notfixed' data-testid='tconfirm-notfixed'>✕ Not fixed — send back to IT</button></form>"
                f"<a class='alt' href='{action}' data-testid='tconfirm-switch-confirm'>It is fixed — confirm instead</a>")
    else:
        stars = "".join(f"<input type='radio' id='s{n}' name='rating' value='{n}'{' checked' if rating == n else ''} data-testid='tconfirm-star-{n}'><label for='s{n}' title='{STARS[n]}'>★</label>" for n in range(5, 0, -1))
        form = (f"{_STAR_CSS}<form method='post' action='{action}' data-testid='tconfirm-form'>{as_who}"
                f"<div class='lbl' style='text-align:center;font-size:14px'>How was the work? Tap 1–5 stars (required)</div><div class='stars'>{stars}</div>"
                f"<p class='muted' style='text-align:center'>1 Poor · 2 Below par · 3 OK · 4 Good · 5 Excellent</p>{name_box}"
                f"<div class='lbl'>Comment (optional)</div><textarea name='note' placeholder='Anything IT should know' data-testid='tconfirm-comment'>{html.escape(note)}</textarea>"
                f"<button class='ok' name='action' value='confirm' data-testid='tconfirm-confirm' style='font-size:18px;padding:16px'>✓ YES, IT IS FIXED — CONFIRM &amp; CLOSE</button></form>"
                f"<a class='alt' style='color:#B91C1C' href='{action}?a=notfixed' data-testid='tconfirm-switch-notfixed'>✕ Not fixed? Tell IT</a>")
    return _page(f"Confirm · {t['ticket_id']}", head + form + _app_link(t["ticket_id"]), 400 if error else 200, head=HEAD)


@router.get("/link/{token}", response_class=HTMLResponse)
async def confirm_page(token: str, a: str = ""):
    rec, t = await _load(token)
    state = _state(rec, t)
    if state != "ok":
        return _closed(state, rec, t)
    return _form(token, rec, t, await _who(rec), "notfixed" if a == "notfixed" else "")


@router.post("/link/{token}", response_class=HTMLResponse)
async def confirm_submit(token: str, request: Request, action: str = Form(...), rating: str = Form(""), note: str = Form(""), name: str = Form("")):
    from routes.tickets import close_confirmed, reopen_not_fixed
    rec, t = await _load(token)
    state = _state(rec, t)
    if state != "ok":
        return _closed(state, rec, t)
    who, note, name = await _who(rec), (note or "").strip()[:500], (name or "").strip()[:80]
    stars = int(rating) if rating.isdigit() and 1 <= int(rating) <= 5 else 0
    mode = "notfixed" if action == "notfixed" else ""
    if not who and len(name) < 2:
        return _form(token, rec, t, who, mode, "Please type your name so IT knows who confirmed.", note, name, stars)
    if action == "confirm" and not stars:
        return _form(token, rec, t, who, "", "Please tap 1 to 5 stars first — the rating is required.", note, name, stars)
    if action == "notfixed" and not note:
        return _form(token, rec, t, who, "notfixed", "Please tell IT what is still wrong.", note, name)
    if action not in ("confirm", "notfixed"):
        return _page("Not allowed", "<h1 class='bad'>Unknown action</h1>", 400, head=HEAD)
    store = t.get("store_name") or t.get("store_id") or ""
    if rec.get("employee_id"):
        by, by_name = rec["employee_id"], who + (" (on the store's behalf, by e-mail)" if rec.get("kind") == "javeed" else " (by e-mail)")
    else:
        by, by_name = f"store:{str(t.get('store_id') or '').upper()}", f"{name} · {store} store (by e-mail)"
    now = datetime.now(timezone.utc)
    claim = await db.tickets.find_one_and_update({"ticket_id": t["ticket_id"], "status": {"$in": list(WAITING)}, "confirm_mail_lock": {"$exists": False}}, {"$set": {"confirm_mail_lock": token[:12]}})
    if not claim:
        return _closed(_state(rec, await db.tickets.find_one({"ticket_id": t["ticket_id"]}, {"_id": 0})), rec, t)
    try:
        if action == "confirm":
            await close_confirmed(t, by, by_name, note, stars, via="email")
        else:
            await reopen_not_fixed(t, by, by_name, note, via="email")
    except HTTPException as e:
        return _page("Could not record", f"<h1 class='bad'>Could not record it</h1><p data-testid='tconfirm-error'>{html.escape(str(e.detail))}</p>{_app_link(t['ticket_id'])}", 400, head=HEAD)
    finally:
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$unset": {"confirm_mail_lock": ""}})
    await db[TOKENS].update_one({"_id": rec["_id"]}, {"$set": {"used_at": now, "used_ip": _ip(request), "action": action, "by_name": by_name}})
    tid = html.escape(t["ticket_id"])
    if action == "confirm":
        body = (f"<h1 class='good'>✓ Thank you — {tid} is closed</h1><p data-testid='tconfirm-done'>You rated the work <b>{stars}/5 ({STARS[stars]})</b>. "
                f"{html.escape(t.get('resolved_by_name') or t.get('assigned_to_name') or 'IT')} has been told.</p>")
    else:
        body = f"<h1 class='bad'>Sent back to IT</h1><p data-testid='tconfirm-done'><b>{tid}</b> is open again — IT sees your note and you will get a new e-mail when it is finished.</p>"
    return _page("Recorded", body + f"<p class='muted' style='margin-top:12px'>Recorded at {_hhmm(now)} GST under {html.escape(by_name)}.</p>" + _app_link(t["ticket_id"]), head=HEAD)


@router.get("/link/{token}/photo/{which}")
async def confirm_photo(token: str, which: str):
    from starlette.responses import Response
    rec, t = await _load(token)
    if _state(rec, t) not in ("ok", "closed") or which not in ("before", "after"):
        raise HTTPException(status_code=404, detail="Not found")
    pics = dict((cid.split("-")[1], (data, sub)) for cid, data, sub in await fix_photo_bytes(t))
    if which not in pics:
        raise HTTPException(status_code=404, detail="No screenshot")
    return Response(content=pics[which][0], media_type=f"image/{pics[which][1]}", headers={"Cache-Control": "private, max-age=300", "Referrer-Policy": "no-referrer"})


@router.post("/{ticket_id}/resend")
async def resend_confirm_mail(ticket_id: str, request: Request):
    """IT on the ticket (assignee / resolver), admins and Javeed re-send the store's confirmation e-mail — 10 minutes apart."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    eid = str(actor.get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "assigned_to": 1, "resolved_by": 1, "status": 1})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if eid not in (str(t.get("assigned_to") or ""), str(t.get("resolved_by") or "")) and not await _can_edit(actor):
        raise HTTPException(status_code=403, detail="Only the IT person on this ticket, admins and Mr. Javeed can re-send the confirmation e-mail")
    if t.get("status") not in WAITING:
        raise HTTPException(status_code=400, detail="This ticket is not waiting for the store's confirmation")
    res = await send_confirm_mail(ticket_id, "resend", by=eid, by_name=actor.get("name") or eid)
    if not res.get("stage"):
        raise HTTPException(status_code=429 if "minutes" in str(res.get("reason")) else 400, detail=f"Not re-sent — {res.get('reason')}")
    res.pop("link", None)
    return {"success": True, **res, "message": f"Confirmation e-mail re-sent to {', '.join(res['to']) or 'nobody'}" + (f" (copy {', '.join(res['cc'])})" if res["cc"] else "") + f" · {res['status']}"}


# ───────────────────────── settings (portal → Store Ticket Escalation) ─────────────────────────
async def _can_edit(actor: dict) -> bool:
    from helpers.session_auth import actor_rank
    return actor_rank(actor) >= 1000 or bool(actor.get("is_admin")) or str(actor.get("employee_id") or "") == "007"


@router.get("/settings")
async def settings_get(request: Request):
    from helpers.session_auth import current_actor
    from routes.ticket_escalation import board_access
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not await board_access(actor):
        raise HTTPException(status_code=403, detail="Store confirmation settings are for admins, directors and the helpdesk team")
    s = await get_settings()
    stores = [b["branch_id"] async for b in db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "branch_id": 1}).sort("branch_id", 1)]
    br = {b["branch_id"]: b async for b in db.branches.find({}, {"_id": 0, "branch_id": 1, "manager_id": 1, "director_id": 1})}
    ids = {x for b in br.values() for x in (b.get("manager_id"), b.get("director_id")) if x} | {s["javeed_id"]}
    people = {u["employee_id"]: {**u, "email": u.get("email") or u.get("work_email") or ""} async for u in db.users.find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1, "email": 1, "work_email": 1})}
    names = {k: v.get("name") for k, v in people.items()}
    rows = []
    for b in stores:
        d, m = people.get((br.get(b) or {}).get("director_id") or "") or {}, people.get((br.get(b) or {}).get("manager_id") or "") or {}
        rows.append({"branch_id": b, "email": (s["store_emails"] or {}).get(b, ""), "head": d.get("name") or "", "head_email": (s["head_emails"] or {}).get(b) or d.get("email") or "",
                     "head_email_on_record": d.get("email") or "", "manager": m.get("name") or "", "manager_email": m.get("email") or ""})
    return {**s, "stores": rows,
            "javeed_name": names.get(s["javeed_id"], s["javeed_id"]), "can_edit": await _can_edit(actor)}


@router.put("/settings")
async def settings_put(body: dict, request: Request):
    import re
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not await _can_edit(actor):
        raise HTTPException(status_code=403, detail="Only admins and Javeed can change the store confirmation e-mails")
    def clean(raw: dict, what: str) -> dict:
        out = {}
        for k, v in (raw or {}).items():
            v = str(v or "").strip().lower()
            if v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", v):
                raise HTTPException(status_code=400, detail=f"{k}: '{v}' is not an e-mail address ({what})")
            if v:
                out[str(k).upper()[:40]] = v
        return out
    emails, heads = clean(body.get("store_emails"), "store"), clean(body.get("head_emails"), "store head")
    rh, jh = int(body.get("remind_hours") or 24), int(body.get("javeed_hours") or 48)
    if not (1 <= rh < jh <= 240):
        raise HTTPException(status_code=400, detail="The reminder must come before the Javeed e-mail (1–240 hours)")
    await db[SETTINGS].update_one({"key": "main"}, {"$set": {"enabled": bool(body.get("enabled", True)), "store_emails": emails, "head_emails": heads, "remind_hours": rh, "javeed_hours": jh,
                                                            "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": actor.get("employee_id"), "updated_by_name": actor.get("name")}}, upsert=True)
    return await settings_get(request)
