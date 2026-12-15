"""pt.593 — The store confirms a finished ticket from e-mail. When IT finishes, the store mailbox gets a bold "please confirm" mail
with ONE button → a page with 1–5 stars (required) that closes the ticket, or "Not fixed" (reason) that sends it back to IT.
pt.596 — the ladder: store_days (3) of daily reminders to the store (mailbox + store manager, WhatsApp to the manager / requester),
then head_days (3) of daily reminders to the store head; still nobody → the store manager and the store head are each fined
(AED 50, off their incentive like the mistake fines) and it goes to Mr. Javeed + the people picked in the settings (daily reminder).
From then on it stays open until one of them (or an admin) confirms it — the store's own links and buttons stop working.
Links are hashed, 7 days, and die as soon as the ticket is no longer waiting for the store. HO / no mailbox → the person who raised it."""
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
DEFAULTS = {"enabled": True, "store_emails": DEFAULT_EMAILS, "head_emails": {}, "javeed_id": "007",   # head_emails: only when the head's employee record has none
            "store_days": 3, "head_days": 3, "escalate_extra_ids": [],
            "no_confirm_fine_on": True, "no_confirm_fine": 50.0, "no_confirm_from": "2026-11-25"}
FINES = "ticket_confirm_fines"
STARS = {1: "Poor", 2: "Below par", 3: "OK", 4: "Good", 5: "Excellent"}


def ladder(s: dict) -> list:
    """[(stage key, who, hours after IT finished)] — first + daily store reminders, daily store-head reminders, then the escalation."""
    sd, hd = int(s["store_days"]), int(s["head_days"])
    out = [("first", "store", 0)] + [(f"store{d + 1}", "store", d * 24) for d in range(1, sd)]
    out += [(f"head{d + 1}", "head", (sd + d) * 24) for d in range(hd)]
    return out + [("escalate", "escalate", (sd + hd) * 24)]


def escalated(t: dict) -> bool:
    return "escalate" in (t.get("confirm_mail_stages") or {})


def stage_due(s: dict, waited: float) -> tuple:
    return [x for x in ladder(s) if x[2] <= waited][-1]


def escalate_ids(s: dict) -> list:
    out = [str(s["javeed_id"])]
    return out + [str(x) for x in s.get("escalate_extra_ids") or [] if str(x) and str(x) not in out]


async def may_confirm_escalated(eid: str) -> bool:
    """After the escalation only Javeed, the picked people and admins can confirm / send it back."""
    if str(eid) in escalate_ids(await get_settings()):
        return True
    u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "role": 1, "is_admin": 1}) or {}
    return u.get("role") in ("superadmin", "coo") or bool(u.get("is_admin"))


async def guard_escalated(t: dict, eid: str) -> None:
    if escalated(t) and not await may_confirm_escalated(eid):
        names = ", ".join([(await _user(e)).get("name") or e for e in escalate_ids(await get_settings())])
        raise HTTPException(status_code=403, detail=f"The store did not confirm in time — only {names} can confirm this ticket now")


async def confirm_people(store: str) -> list:
    """[(employee_id, role)] fined when nobody confirms: the store manager and the store head (director)."""
    from helpers.branch_scope import normalize_branch
    code = normalize_branch(store or "")
    if not code or code == "HO":
        return []
    b = await db.branches.find_one({"branch_id": code}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
    out = []
    for role, eid in (("store_manager", b.get("manager_id")), ("store_head", b.get("director_id"))):
        if eid and str(eid) not in {e for e, _ in out}:
            out.append((str(eid), role))
    return out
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


async def recipients(t: dict, s: dict, who: str = "store") -> dict:
    """who=store → To: the store mailbox (else the person who raised it) · Cc: the store manager. who=head → To: the store head · Cc: the
    store mailbox + manager (no head e-mail → the store's addresses). Official e-mails only; HO → the person who raised it."""
    store = str(t.get("store_id") or "").upper()
    mailbox = str((s.get("store_emails") or {}).get(store) or "").strip()
    raiser = await _user(t.get("created_by"))
    base = [{"kind": "store", "email": mailbox, "name": f"{t.get('store_name') or store} store"}] if mailbox else \
           [{"kind": "requester", "email": raiser.get("email") or "", "name": raiser.get("name") or t.get("created_by_name") or "", "employee_id": raiser.get("employee_id")}]
    people = {}
    if store and store != "HO":
        b = await db.branches.find_one({"branch_id": store}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
        for role, eid in (("head", b.get("director_id")), ("manager", b.get("manager_id"))):
            p = await _user(eid)
            mail = str(((s.get("head_emails") or {}).get(store) if role == "head" else "") or p.get("email") or "").strip()
            if mail and p.get("is_active") is not False:
                people[role] = {"kind": role, "email": mail, "name": p.get("name") or "", "employee_id": p.get("employee_id") or ""}
    from routes.ticket_item_handover import confirm_person   # pt.650 — a named receiver gets the mail himself · Head Office: the person's manager is the 'head'
    cp = await confirm_person(t)
    if cp["named"]:
        rec = await _user(cp["employee_id"])
        if rec.get("email") and rec.get("is_active") is not False:
            base = [{"kind": "requester", "email": rec["email"], "name": rec.get("name") or cp["name"], "employee_id": rec.get("employee_id")}]
    if not people.get("head") and cp["manager_id"]:
        m = await _user(cp["manager_id"])
        if m.get("email") and m.get("is_active") is not False:
            people["head"] = {"kind": "head", "email": m["email"], "name": m.get("name") or "", "employee_id": m.get("employee_id") or ""}
    if who == "head" and people.get("head"):
        to, cc = [people["head"]], base + ([people["manager"]] if people.get("manager") else [])
    else:
        to, cc = base, [people["manager"]] if people.get("manager") else []
    seen, cc2 = {r["email"].lower() for r in to if r["email"]}, []
    for r in cc:
        if r["email"] and r["email"].lower() not in seen:
            seen.add(r["email"].lower())
            cc2.append(r)
    return {"to": [r for r in to if r["email"]], "cc": cc2, "qa": bool(raiser.get("is_test_account")), "head": people.get("head"), "manager": people.get("manager"),
            "person": cp["name"] if cp["by_person"] else "", "received": cp["named"]}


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


def _mail_html(t: dict, link: str, who: str, stage: str, info: dict, photos: bool = False) -> str:
    rows = "".join(f"<tr><td style='padding:6px 10px;color:#6B7280;font-size:13px;white-space:nowrap;vertical-align:top'>{html.escape(k)}</td>"
                   f"<td style='padding:6px 10px;font-size:14px;font-weight:600;color:#111827'>{html.escape(str(v))}</td></tr>" for k, v in _rows(t))
    tid = html.escape(t["ticket_id"])
    e = {k: html.escape(str(v)) for k, v in info.items()}
    fine = f" the store manager and the store head are <b>each fined AED {info['fine']:g}</b> and" if info.get("fine") else ""
    if who == "escalate":
        top = (f"<p style='font-size:15px;margin:0 0 8px'><b>{e.get('to_name') or 'Hello'}</b>, nobody at the store has confirmed this ticket for <b>{e['days']} days</b> "
               f"— not the store team (3 days of reminders) and not the store head{' (' + e['head_name'] + ')' if info.get('head_name') else ''}.</p>"
               f"<p style='font-size:14px;margin:0 0 14px'>{'The store manager and the store head were each fined AED ' + format(info['fine'], 'g') + '. ' if info.get('fine') else ''}"
               f"Please check and confirm it on the store's behalf. <b>It stays open until you (or another person on the list) confirm it</b> — the store can no longer close it.</p>")
        btn = "CONFIRM ON THE STORE'S BEHALF"
    elif who == "head":
        top = (f"<p style='font-size:22px;font-weight:900;color:#B91C1C;margin:0 0 10px'>{'' if info.get('person') else 'STORE HEAD — '}PLEASE CONFIRM THIS TICKET</p>"
               f"<p style='font-size:15px;margin:0 0 6px'><b>{e.get('head_name') or 'Store head'}</b>, IT finished the work below <b>{e['days']} days ago</b> and {e.get('person') or 'the store'} has not confirmed it. "
               f"<b>Please check it and press the button</b> (day {e['n']} of {e['of']}).</p>"
               f"<p style='font-size:14px;margin:0 0 14px'>If nobody confirms by <b>{e['fine_on']}</b>,{fine} it goes to Mr. Javeed.</p>")
        btn = "✓ CONFIRM &amp; RATE"
    else:
        lead = "REMINDER — " if stage != "first" else ""
        day = f" (day {e['n']} of {e['of']})" if stage not in ("first", "resend") else ""
        top = (f"<p style='font-size:22px;font-weight:900;color:#B91C1C;margin:0 0 10px;letter-spacing:.01em'>{lead}{'PLEASE CONFIRM YOU RECEIVED IT' if info.get('received') else 'PLEASE CONFIRM THIS TICKET IS FIXED'}</p>"
               f"<p style='font-size:15px;margin:0 0 6px'><b>{e.get('person') or 'Store team'}:</b> IT has finished the work below. <b>Please check it and press the button</b>{day}.</p>"
               f"<p style='font-size:14px;margin:0 0 14px'>Pressing <b>Confirm</b> closes the ticket — choose 1 to 5 stars for the work. "
               f"Not fixed? Use the same button and choose <b>“Not fixed”</b>. Not confirmed by <b>{e['head_on']}</b> → it goes to the store head; "
               f"still not confirmed by <b>{e['fine_on']}</b> →{fine or ''} it goes to Mr. Javeed.</p>")
        btn = "✓ CONFIRM &amp; RATE"
    return (f"<div style='font-family:Segoe UI,Arial,sans-serif;max-width:620px;margin:auto;color:#1F2937'>"
            f"<div style='background:#C04365;color:#fff;padding:12px 18px;font-size:12px;letter-spacing:.14em;font-weight:700;text-transform:uppercase'>Nishka One · Helpdesk · {tid}</div>"
            f"<div style='padding:20px 18px;border:1px solid #F3C3D0;border-top:0'>{top}"
            f"<table style='border-collapse:collapse;width:100%;background:#FDF2F5;border-radius:10px;margin-bottom:18px'>{rows}</table>"
            f"{_photos_html('cid:fix-before', 'cid:fix-after') if photos else ''}"
            f"<a href='{html.escape(link)}' style='display:block;text-align:center;background:#0F766E;color:#fff;text-decoration:none;font-weight:900;font-size:20px;padding:18px;border-radius:999px;letter-spacing:.03em'>{btn}</a>"
            f"<p style='font-size:12px;color:#6B7280;margin-top:14px'>The button works for {DAYS} days without signing in. You can also confirm inside the Nishka One app.</p></div></div>")


def _who_of(stage: str) -> str:
    return "head" if stage.startswith("head") else "escalate" if stage == "escalate" else "store"


async def ladder_info(t: dict, s: dict, waited: float = 0.0) -> dict:
    """Dates and numbers the e-mails / WhatsApp texts quote."""
    since = _utc(t.get("resolved_at")) or datetime.now(timezone.utc)
    sd, hd = int(s["store_days"]), int(s["head_days"])
    fine = float(s["no_confirm_fine"]) if s.get("no_confirm_fine_on") and fine_applies(t, s) and str(t.get("store_id") or "").upper() not in ("", "HO") else 0.0
    return {"days": int(waited // 24), "head_on": _hhmm(since + timedelta(days=sd)), "fine_on": _hhmm(since + timedelta(days=sd + hd)), "fine": fine}


def fine_applies(t: dict, s: dict) -> bool:
    since = _utc(t.get("resolved_at"))
    return bool(since and (since + timedelta(hours=4)).strftime("%Y-%m-%d") >= str(s.get("no_confirm_from") or "0000"))


async def send_confirm_mail(ticket_id: str, stage: str, waited: float = 0.0, by: str = "system", by_name: str = "Nishka One") -> dict:
    """stage: first (IT finished) · store2.. (store reminders) · head1.. (store head) · escalate (Javeed + picked people, one e-mail each,
    each with their own link) · resend. Claims the stage first so a mail never goes twice."""
    from routes.email_service import send_email
    s = await get_settings()
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0, "setup_checklist": 0})
    if not s["enabled"] or not t or t.get("status") not in WAITING or t.get("setup_for_pr"):
        return {"sent": False, "reason": "not waiting for the store"}
    now = datetime.now(timezone.utc)
    if stage == "resend":   # IT / admin presses "Resend" — 10 minutes apart, never touches the ladder
        q, claim = {"ticket_id": ticket_id, "$or": [{"confirm_mail_resent_at": None}, {"confirm_mail_resent_at": {"$lt": (now - timedelta(minutes=RESEND_GAP_MIN)).isoformat()}}]}, {"confirm_mail_resent_at": now.isoformat()}
    elif stage == "first":
        q, claim = {"ticket_id": ticket_id}, {"confirm_mail_stages": {"first": now.isoformat()}}
    else:
        q, claim = {"ticket_id": ticket_id, f"confirm_mail_stages.{stage}": {"$exists": False}}, {f"confirm_mail_stages.{stage}": now.isoformat()}
    if not await db.tickets.find_one_and_update(q, {"$set": claim}):
        return {"sent": False, "reason": f"sent less than {RESEND_GAP_MIN} minutes ago" if stage == "resend" else "already sent"}
    who_kind = _who_of(stage)
    who = await recipients(t, s, "head" if who_kind == "head" else "store")
    info = await ladder_info(t, s, waited)
    keys = [k for k, w, _ in ladder(s) if w == who_kind]
    info.update(n=(keys.index(stage) + 1) if stage in keys else 1, of=len(keys), head_name=(who.get("head") or {}).get("name") or "", person=who.get("person") or "", received=bool(who.get("received")))
    test = "[TEST] " if t.get("is_test") else ""
    store = t.get("store_name") or t.get("store_id") or ""
    days = int(waited // 24)
    if who_kind == "escalate":
        sends = []
        for eid in escalate_ids(s):
            p = await _user(eid)
            if p.get("email") and p.get("is_active") is not False:
                sends.append(([{"kind": "escalate", "email": p["email"], "name": p.get("name") or eid, "employee_id": eid}], [], await _mint(t, "javeed", eid, p["email"]), p.get("name") or eid))
        subject = f"{test}No store confirmation for {days} days · {ticket_id} · {store} — please confirm on the store's behalf"
    else:
        first = who["to"][0] if who["to"] else {}
        sends = [(who["to"], who["cc"], await _mint(t, first.get("kind") or "store", first.get("employee_id") or "", first.get("email") or ""), "")]
        done = "you received it" if who.get("received") else f"{ticket_id} is fixed"
        subject = {"first": f"{test}ACTION NEEDED · Please confirm {done} · {ticket_id if who.get('received') else store}", "resend": f"{test}RESENT · Please confirm {done} · {ticket_id if who.get('received') else store}"}.get(stage) or (
            f"{test}STORE HEAD · {store} has not confirmed {ticket_id} for {days} days — please confirm ({info['n']}/{info['of']})" if who_kind == "head"
            else f"{test}REMINDER {info['n']}/{info['of']} · Please confirm {ticket_id} is fixed · {store}")
    photos = None
    entries, link = [], ""
    for to, cc, lk, to_name in sends or [([], [], "", "")]:
        link = link or lk
        if not to:
            res = {"success": False, "reason": "no e-mail address"}
        elif who["qa"]:   # a QA test account's ticket never mails a real store / head / Javeed
            res = {"success": False, "skipped": "QA ticket"}
        else:
            try:
                photos = await fix_photo_bytes(t) if photos is None else photos
                res = await send_email([r["email"] for r in to], subject, _mail_html(t, lk, who_kind, stage, {**info, "to_name": to_name}, photos=bool(photos)),
                                       cc=[r["email"] for r in cc] or None, inline_images=photos or None)
            except Exception as e:  # noqa: BLE001
                res = {"success": False, "error": str(e)[:200]}
        status = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else f"not sent: {res.get('skipped') or res.get('reason') or res.get('error') or 'unknown'}"
        entries.append({"stage": stage, "at": now.isoformat(), "to": [r["email"] for r in to], "cc": [r["email"] for r in cc], "status": status})
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$push": {"confirm_mails": {"$each": entries, "$slice": -20}}})
    label = {"first": "Confirmation e-mail", "resend": "Confirmation e-mail re-sent", "escalate": "No-confirmation e-mail to " + ", ".join(n for *_, n in sends if n)}.get(stage) or (
        f"Store head reminder {info['n']}/{info['of']}" if who_kind == "head" else f"Store reminder {info['n']}/{info['of']}")
    for entry in entries:
        await db.ticket_activity.insert_one({"log_id": f"LOG-{secrets.token_hex(4).upper()}", "ticket_id": ticket_id, "action": f"confirm_mail_{stage}", "performed_by": by, "performed_by_name": by_name,
                                             "details": f"{label} → {', '.join(entry['to']) or 'nobody'}" + (f" · copy {', '.join(entry['cc'])}" if entry["cc"] else "") + f" · {entry['status']}", "created_at": now})
    first = entries[0]
    return {**first, "to": [x for e in entries for x in e["to"]], "cc": [x for e in entries for x in e["cc"]], "sent": any(e["status"] == "sent" for e in entries), "link": link, "rows": entries}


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


async def record_no_confirm_fines(t: dict, s: dict, waited: float) -> list:
    """The store manager and the store head are each fined once per ticket (idempotent: fine_id = NCF-<ticket>-<employee>)."""
    if not s.get("no_confirm_fine_on") or not fine_applies(t, s) or float(s.get("no_confirm_fine") or 0) <= 0:
        return []
    from helpers.branch_scope import normalize_branch
    now, out = datetime.now(timezone.utc), []
    for eid, role in await confirm_people(t.get("store_id") or ""):
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "is_active": 1, "is_test_account": 1}) or {}
        if u.get("is_active") is False or (t.get("is_test") and not u.get("is_test_account")):   # QA tickets only ever fine QA accounts
            continue
        fid = f"NCF-{t['ticket_id']}-{eid}"
        doc = {"fine_id": fid, "ticket_id": t["ticket_id"], "employee_id": eid, "name": u.get("name") or eid, "role": role, "store": normalize_branch(t.get("store_id") or ""),
               "amount": round(float(s["no_confirm_fine"]), 2), "at": now, "resolved_at": t.get("resolved_at"), "waited_hours": round(waited, 1), "title": t.get("title") or "", "is_test": bool(t.get("is_test"))}
        r = await db[FINES].update_one({"fine_id": fid}, {"$setOnInsert": doc}, upsert=True)
        if r.upserted_id is not None:
            out.append(doc)
    if out:
        await db.ticket_activity.insert_one({"log_id": f"LOG-{secrets.token_hex(4).upper()}", "ticket_id": t["ticket_id"], "action": "no_confirm_fined", "performed_by": "system", "performed_by_name": "Nishka One",
                                             "details": "Not confirmed in time — fined AED " + format(float(s["no_confirm_fine"]), "g") + " each: " + ", ".join(f"{d['name']} ({d['role'].replace('_', ' ')})" for d in out), "created_at": now})
    return out


async def ladder_step(t: dict, waited: float, dry_run: bool = False) -> Optional[dict]:
    """Hourly (from the confirmation job): the one stage that is due now — e-mail + WhatsApp / bell, fines on the escalation."""
    from routes.ticket_escalation import _ping, ticket_link
    s = await get_settings()
    if not s["enabled"] or t.get("setup_for_pr"):
        return None
    done = t.get("confirm_mail_stages") or {}
    stage, who, esc_h = stage_due(s, waited)
    if stage == "escalate" and stage in done:
        return await escalate_reminder(t, s, waited, int((waited - esc_h) // 24), dry_run)
    if stage in done:
        return None
    if dry_run:
        return {"stage": stage, "who": who, "action": "would_send"}
    res = await send_confirm_mail(t["ticket_id"], stage, waited)
    if not res.get("stage"):
        return None
    info = await ladder_info(t, s, waited)
    tid, link, store = t["ticket_id"], ticket_link(t["ticket_id"]), t.get("store_name") or t.get("store_id") or ""
    what = f"{tid} · {store} · {t.get('title') or ''}"
    keys = [k for k, w, _ in ladder(s) if w == who]
    n = (keys.index(stage) + 1) if stage in keys else 1
    pings, fines = [], []
    if who == "store" and stage != "first":
        b = await db.branches.find_one({"branch_id": str(t.get("store_id") or "").upper()}, {"_id": 0, "manager_id": 1}) or {}
        from routes.ticket_item_handover import named_person   # pt.650 — the person the item was handed to is reminded too
        for eid in dict.fromkeys(x for x in (named_person(t)[0], str(t.get("created_by") or ""), str(b.get("manager_id") or "")) if x):
            msg = f"IT finished it {int(waited)} h ago. Please confirm 'Yes, fixed' or 'Not fixed' in the app (day {n} of {len(keys)}) — after {info['head_on']} it goes to the store head."
            pings.append(await _ping(eid, f"Please confirm the fix · {tid}", msg, f"✅ Please confirm · {what} | {msg} | Open: {link}", "ticket_confirm_nudge", tid))
    elif who == "head":
        head = (await db.branches.find_one({"branch_id": str(t.get("store_id") or "").upper()}, {"_id": 0, "director_id": 1}) or {}).get("director_id")
        if not head:   # pt.650 — Head Office has no store head: the manager of the person who is asked
            from routes.ticket_item_handover import confirm_person
            head = (await confirm_person(t))["manager_id"]
        if head:
            fine = f" you and the store manager are each fined AED {info['fine']:g} and" if info["fine"] else ""
            msg = f"The store has not confirmed {tid} for {int(waited // 24)} days. Please check and confirm (day {n} of {len(keys)}). Not confirmed by {info['fine_on']} →{fine} it goes to Mr. Javeed."
            pings.append(await _ping(str(head), f"Store head · please confirm {tid}", msg, f"⚠️ Store head · {what} | {msg} | Open: {link}", "ticket_confirm_head", tid))
    elif who == "escalate":
        fines = await record_no_confirm_fines(t, s, waited)
        for d in fines:
            msg = f"{tid} ({store}) was not confirmed for {int(waited // 24)} days after IT finished it — a fine of AED {d['amount']:g} is taken from your incentive."
            pings.append(await _ping(d["employee_id"], f"Fine · ticket not confirmed · {tid}", msg, f"❌ Fine AED {d['amount']:g} · {msg} | Open: {link}", "ticket_confirm_fine", tid))
        fined = f" Store manager + store head fined AED {info['fine']:g} each." if fines else ""
        for eid in escalate_ids(s):
            msg = f"Nobody confirmed {tid} ({store}) for {int(waited // 24)} days.{fined} Please confirm on the store's behalf — it stays open until you do."
            pings.append(await _ping(eid, f"Not confirmed · {tid}", msg, f"🔔 {what} | {msg} | Open: {link}", "ticket_confirm_escalated", tid))
    if pings:
        await db.tickets.update_one({"ticket_id": tid}, {"$push": {"confirm_nudges": {"n": len(t.get("confirm_nudges") or []) + 1, "stage": stage, "at": datetime.now(timezone.utc).isoformat(),
                                                                                       "waited_hours": round(waited, 1), "notified": pings}}})
    return {"stage": stage, "who": who, "mail": res.get("status"), "notified": pings, "fines": [d["fine_id"] for d in fines]}


async def escalate_reminder(t: dict, s: dict, waited: float, day: int, dry_run: bool = False) -> Optional[dict]:
    """Escalated and still open → one reminder a day (bell + WhatsApp) to Javeed + the picked people until one of them confirms."""
    from routes.ticket_escalation import _ping, ticket_link
    key = f"escalate_r{day}"
    if day < 1 or key in (t.get("confirm_mail_stages") or {}):
        return None
    if dry_run:
        return {"stage": key, "who": "escalate", "action": "would_remind"}
    if not await db.tickets.find_one_and_update({"ticket_id": t["ticket_id"], f"confirm_mail_stages.{key}": {"$exists": False}}, {"$set": {f"confirm_mail_stages.{key}": datetime.now(timezone.utc).isoformat()}}):
        return None
    tid, store = t["ticket_id"], t.get("store_name") or t.get("store_id") or ""
    msg = f"{tid} ({store}) is still waiting for your confirmation — {int(waited // 24)} days since IT finished. It stays open until you confirm it."
    pings = [await _ping(eid, f"Still not confirmed · {tid}", msg, f"🔔 Reminder · {tid} · {store} | {msg} | Open: {ticket_link(tid)}", "ticket_confirm_escalated", tid) for eid in escalate_ids(s)]
    await db.tickets.update_one({"ticket_id": tid}, {"$push": {"confirm_nudges": {"n": len(t.get("confirm_nudges") or []) + 1, "stage": key, "at": datetime.now(timezone.utc).isoformat(),
                                                                               "waited_hours": round(waited, 1), "notified": pings}}})
    return {"stage": key, "who": "escalate", "mail": "", "notified": pings, "fines": []}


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
    if escalated(t) and rec.get("kind") != "javeed":
        return "escalated"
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
               "expired": ("This link has expired", f"Buttons work {DAYS} days. Open <b>{tid}</b> in the app to confirm."),
               "escalated": ("Now with Mr. Javeed", f"<b>{tid}</b> was not confirmed in time, so it went to Mr. Javeed — only he (or the people he picked) can confirm it now.")}.get(state, ("This link is not valid", "Please use the button in the e-mail, or open Helpdesk in the Nishka One app."))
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
    ids = {x for b in br.values() for x in (b.get("manager_id"), b.get("director_id")) if x} | set(escalate_ids(s))
    people = {u["employee_id"]: {**u, "email": u.get("email") or u.get("work_email") or ""} async for u in db.users.find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1, "email": 1, "work_email": 1})}
    names = {k: v.get("name") for k, v in people.items()}
    rows = []
    for b in stores:
        d, m = people.get((br.get(b) or {}).get("director_id") or "") or {}, people.get((br.get(b) or {}).get("manager_id") or "") or {}
        rows.append({"branch_id": b, "email": (s["store_emails"] or {}).get(b, ""), "head": d.get("name") or "", "head_email": (s["head_emails"] or {}).get(b) or d.get("email") or "",
                     "head_email_on_record": d.get("email") or "", "manager": m.get("name") or "", "manager_email": m.get("email") or ""})
    return {**s, "stores": rows, "escalate_people": [{"employee_id": e, "name": names.get(e, e)} for e in escalate_ids(s)],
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
    num = {}
    for k, lo, hi in (("store_days", 1, 10), ("head_days", 1, 10)):
        try:
            num[k] = int(body.get(k, DEFAULTS[k]))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail=f"{k.replace('_', ' ')} must be a number")
        if not (lo <= num[k] <= hi):
            raise HTTPException(status_code=400, detail=f"{k.replace('_', ' ').capitalize()} must be {lo}–{hi}")
    try:
        fine = round(float(body.get("no_confirm_fine", DEFAULTS["no_confirm_fine"])), 2)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="The fine must be a number")
    if not (0 <= fine <= 10000):
        raise HTTPException(status_code=400, detail="The fine must be AED 0–10,000")
    extra = []
    for x in body.get("escalate_extra_ids") or []:
        x = str(x or "").strip()
        if x and x != DEFAULTS["javeed_id"] and x not in extra:
            if not await db.users.find_one({"employee_id": x, "is_active": {"$ne": False}}, {"_id": 1}):
                raise HTTPException(status_code=400, detail=f"Employee {x} is not an active employee")
            extra.append(x)
    await db[SETTINGS].update_one({"key": "main"}, {"$set": {"enabled": bool(body.get("enabled", True)), "store_emails": emails, "head_emails": heads, **num, "no_confirm_fine": fine,
                                                            "no_confirm_fine_on": bool(body.get("no_confirm_fine_on", True)), "escalate_extra_ids": extra[:10],
                                                            "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": actor.get("employee_id"), "updated_by_name": actor.get("name")}}, upsert=True)
    return await settings_get(request)
