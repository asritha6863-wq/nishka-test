"""pt.531 — Trial delivery for the restarted scheduled jobs: while a job runs in trial, every WhatsApp / e-mail / in-app message it
produces goes to ONE person (007) instead of the real recipient. The first SAMPLES of each kind arrive as real messages headed
"TRIAL · <job> — would go to <who>"; the rest are only counted. Messages meant for the trial person themself go through as normal.
Hooked inside whatsapp_service.send_whatsapp_text / send_whatsapp_template, email_service.send_email* and helpers.notifications."""
import logging
from contextvars import ContextVar
from typing import Any, Dict, List, Optional

from database import db

logger = logging.getLogger(__name__)
TRIAL: ContextVar[Optional[Dict[str, Any]]] = ContextVar("delivery_trial", default=None)
SAMPLES = {"whatsapp": 2, "email": 1, "inapp": 1}


def active() -> Optional[Dict[str, Any]]:
    return TRIAL.get()


def _digits(s) -> str:
    return "".join(c for c in str(s or "") if c.isdigit())


def _mask(phone: str) -> str:
    d = _digits(phone)
    return f"+{d[:5]}•••{d[-3:]}" if len(d) > 8 else d


async def begin(job: str, label: str, to_eid: str = "007"):
    """Start a trial context for this task → (token, state). Call end(token) when the job is done."""
    from helpers.email_settings import normalize_phone_intl
    from helpers.security_alerts import login_alert_email
    from routes.otp_auth import _choose_otp_mobile
    u = await db.users.find_one({"employee_id": to_eid}, {"_id": 0}) or {}
    raw, _ = _choose_otp_mobile(u)
    st = {"job": job, "label": label, "to": to_eid, "to_name": u.get("name") or to_eid,
          "mobile": normalize_phone_intl(raw, nationality=u.get("nationality")) if raw else "", "email": login_alert_email(u)[0] if u else "",
          "counts": {"whatsapp": 0, "email": 0, "inapp": 0}, "sent": {"whatsapp": 0, "email": 0, "inapp": 0}, "who": []}
    return TRIAL.set(st), st


def end(token) -> None:
    TRIAL.reset(token)


def _note(st: Dict[str, Any], who: str) -> None:
    if who and who not in st["who"] and len(st["who"]) < 40:
        st["who"].append(who)


async def _who(ctx: Optional[Dict[str, Any]], phone: str) -> str:
    ctx = ctx or {}
    if ctx.get("employee_id"):
        u = await db.users.find_one({"employee_id": str(ctx["employee_id"])}, {"_id": 0, "name": 1})
        return f"{((u or {}).get('name') or '').title()} ({ctx['employee_id']})".strip()
    if ctx.get("invoice_number"):
        return f"customer {_mask(phone)} (invoice {ctx['invoice_number']})"
    return _mask(phone)


async def whatsapp(phone: str, text: str, ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    st = TRIAL.get()
    own = bool(st["mobile"]) and _digits(phone)[-9:] == _digits(st["mobile"])[-9:]
    if not own:
        st["counts"]["whatsapp"] += 1
        _note(st, await _who(ctx, phone))
        if st["sent"]["whatsapp"] >= SAMPLES["whatsapp"] or not st["mobile"]:
            return {"success": True, "trial": "counted_only"}
        st["sent"]["whatsapp"] += 1
        text = f"🧪 TRIAL · {st['label']} — would go to {await _who(ctx, phone)}\n\n{text}"
    tok = TRIAL.set(None)
    try:
        from routes.whatsapp_service import send_whatsapp_text
        res = await send_whatsapp_text(st["mobile"], text, context={"module": "helpers.delivery_trial", "kind": "trial_sample" if not own else (ctx or {}).get("kind") or "", "employee_id": st["to"]})
    finally:
        TRIAL.reset(tok)
    return {**res, "trial": "own" if own else "sample_to_trial_recipient"}


async def email(to_emails: List[str], subject: str, html_body: str, attachments: Optional[List[tuple]] = None, cc: Optional[List[str]] = None) -> Dict[str, Any]:
    st = TRIAL.get()
    to = [str(e) for e in (to_emails or []) + (cc or []) if e]
    own = bool(st["email"]) and [e.lower() for e in to] == [st["email"].lower()]
    if not own:
        st["counts"]["email"] += 1
        _note(st, ", ".join(to)[:120])
        if st["sent"]["email"] >= SAMPLES["email"] or not st["email"]:
            return {"success": True, "trial": "counted_only"}
        st["sent"]["email"] += 1
        subject = f"[TRIAL → would go to {', '.join(to)[:120]}] {subject}"
        html_body = (f"<div style='background:#FEF3C7;border:1px solid #F59E0B;border-radius:8px;padding:10px 12px;margin-bottom:12px;font-family:Arial,sans-serif;font-size:13px'>"
                     f"🧪 <b>Trial · {st['label']}</b> — this e-mail would go to {', '.join(to)[:300]}. During the trial only you receive it.</div>") + html_body
    tok = TRIAL.set(None)
    try:
        from routes import email_service as es
        res = await (es.send_email_with_attachments([st["email"]], subject, html_body, attachments) if attachments else es.send_email([st["email"]], subject, html_body))
    finally:
        TRIAL.reset(tok)
    return {**res, "trial": "own" if own else "sample_to_trial_recipient"}


async def inapp(employee_ids: List[str], title: str, message: str, notification_type: str, reference_type: Optional[str], reference_id: Optional[str]) -> int:
    st = TRIAL.get()
    ids = [str(i) for i in dict.fromkeys(employee_ids or []) if i]
    others = [i for i in ids if i != st["to"]]
    tok = TRIAL.set(None)
    try:
        from helpers.notifications import create_bulk_notifications
        if st["to"] in ids:
            await create_bulk_notifications([st["to"]], title, message, notification_type, reference_type, reference_id)
        if others:
            st["counts"]["inapp"] += len(others)
            names = []
            for i in others[:3]:
                n = await _who({"employee_id": i}, "")
                names.append(n)
                _note(st, n)
            if st["sent"]["inapp"] < SAMPLES["inapp"]:
                st["sent"]["inapp"] += 1
                more = f" +{len(others) - 3} more" if len(others) > 3 else ""
                await create_bulk_notifications([st["to"]], f"🧪 TRIAL · {title}"[:120], f"Would go to {', '.join(names)}{more}: {message}", notification_type, reference_type, reference_id)
    finally:
        TRIAL.reset(tok)
    return len(ids)


def summary(st: Dict[str, Any]) -> Dict[str, Any]:
    return {"counts": dict(st["counts"]), "samples": dict(st["sent"]), "would_reach": st["who"][:40]}
