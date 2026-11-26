"""pt.605 — owner 26/11/2026: nothing reaches a store head on a Monday. Every WhatsApp / e-mail that would go to a store head on a
Monday (UAE) is held and sent on Tuesday at 10:00 UAE — on BOTH channels: the held WhatsApp texts also arrive as one e-mail, the
held e-mails are also listed on WhatsApp. Store heads = each active store's Director (the Manager where there is no Director) +
the CRM store heads; never 007 / Super Admin / MD / Chairman / portal admins. Sign-in, unlock and password codes are never held.
In-app bells are not held. Switch: app_settings key 'store_head_monday_hold' {enabled}."""
import base64
import contextvars
import html as _html
import logging
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from database import db
from helpers.branch_scope import normalize_branch
from helpers.email_settings import normalize_phone_intl

logger = logging.getLogger(__name__)
HOLD = "store_head_monday_hold"
SETTING_KEY = "store_head_monday_hold"
UAE = timedelta(hours=4)
RELEASE_HOUR = 10
MAX_BYTES = 8_000_000
TOP_ROLES = {"superadmin", "coo", "md", "chairman"}
SECRET_SOURCES = ("routes.otp_auth", "routes.account_unlock", "routes.portal_login", "routes.signin_security")
SECRET_WORDS = ("otp", "signin", "sign-in", "sign_in", "unlock", "login", "password", "verification code", "one-time code")
_RELEASING = contextvars.ContextVar("store_head_releasing", default=False)
_CACHE = {"at": 0.0, "v": None}
_indexed = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def is_monday(now: Optional[datetime] = None) -> bool:
    return ((now or _now()) + UAE).weekday() == 0


def release_at(now: Optional[datetime] = None) -> datetime:
    """The coming Tuesday 10:00 UAE (in UTC)."""
    u = (now or _now()) + UAE
    tue = (u + timedelta(days=(1 - u.weekday()) % 7)).replace(hour=RELEASE_HOUR, minute=0, second=0, microsecond=0)
    return tue - UAE


async def enabled() -> bool:
    doc = await db.app_settings.find_one({"key": SETTING_KEY}, {"_id": 0, "enabled": 1}) or {}
    return doc.get("enabled", True) is not False


def _digits(v) -> str:
    return re.sub(r"\D", "", normalize_phone_intl(v) or "") if v else ""


async def heads(force: bool = False) -> dict:
    """{ids, phones: {digits: [eid]}, emails: {addr: [eid]}} — a number / address counts only when every active record on it is a store head."""
    if not force and _CACHE["v"] is not None and time.monotonic() - _CACHE["at"] < 600:
        return _CACHE["v"]
    ids = set()
    async for b in db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "branch_id": 1, "director_id": 1, "manager_id": 1}):
        if normalize_branch(b.get("branch_id") or "") in ("HO", ""):
            continue
        h = str(b.get("director_id") or "").strip() or str(b.get("manager_id") or "").strip()
        if h:
            ids.add(h)
    async for u in db.users.find({"customer_store_head": True}, {"_id": 0, "employee_id": 1}):
        ids.add(str(u["employee_id"]))
    keep, phones, mails = set(), {}, {}
    proj = {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "email": 1, "work_email": 1, "personal_email": 1}
    async for u in db.users.find({"is_active": {"$ne": False}}, proj):
        eid = str(u.get("employee_id") or "")
        head = eid in ids and eid != "007" and u.get("is_admin") is not True and str(u.get("role") or "").lower() not in TOP_ROLES
        if head:
            keep.add(eid)
        for f in ("official_mobile", "mobile_number", "personal_mobile"):
            d = _digits(u.get(f))
            if d:
                phones.setdefault(d, set()).add((eid, head))
        for f in ("email", "work_email", "personal_email"):
            a = str(u.get(f) or "").strip().lower()
            if "@" in a:
                mails.setdefault(a, set()).add((eid, head))
    only = lambda m: {k: sorted({e for e, _ in v}) for k, v in m.items() if all(h for _, h in v)}  # noqa: E731
    _CACHE.update(at=time.monotonic(), v={"ids": keep, "phones": only(phones), "emails": only(mails)})
    return _CACHE["v"]


def _secret(src: str, kind: str = "", subject: str = "") -> bool:
    low = f"{kind} {subject}".lower()
    return src in SECRET_SOURCES or any(w in low for w in SECRET_WORDS)


async def _ensure_index() -> None:
    global _indexed
    if not _indexed:
        await db[HOLD].create_index([("status", 1), ("release_at", 1)])
        await db[HOLD].create_index("hold_id", unique=True)
        _indexed = True


async def _active() -> bool:
    return not _RELEASING.get() and is_monday() and await enabled()


async def hold_whatsapp(phone: str, text: str, ctx: dict, caller: str) -> Optional[dict]:
    """Held → the reply send_whatsapp_text returns; None → send now."""
    if not await _active() or _secret(str(ctx.get("module") or caller or ""), str(ctx.get("kind") or "")) or _secret(caller):
        return None
    h = await heads()
    eid = str(ctx.get("employee_id") or "")
    who = ([eid] if eid in h["ids"] else []) if eid else h["phones"].get(_digits(phone)) or []
    if not who:
        return None
    await _ensure_index()
    hid = str(uuid.uuid4())
    await db[HOLD].insert_one({"hold_id": hid, "channel": "whatsapp", "employee_ids": who, "phone": phone, "text": text,
                               "context": {k: (v if isinstance(v, (str, int, float, bool)) or v is None else str(v)) for k, v in (ctx or {}).items()},
                               "caller": caller, "held_at": _now().isoformat(), "release_at": release_at().isoformat(), "status": "held"})
    return {"success": True, "held": True, "hold_id": hid, "message": "Store head on a Monday — held for Tuesday 10:00 UAE"}


async def hold_email(fn: str, to: list, cc: Optional[list], subject: str, html: str, caller: str = "", attachments: Optional[list] = None,
                     inline: Optional[list] = None) -> tuple:
    """(to_now, cc_now, hold_id) — the store heads' copy is held, everybody else still gets it now."""
    if not await _active() or _secret(caller, "", subject):
        return to, cc, None
    h = await heads()
    head_addrs = [a for a in list(to or []) + list(cc or []) if str(a).strip().lower() in h["emails"]]
    if not head_addrs:
        return to, cc, None
    size = sum(len(a[1]) for a in attachments or []) + sum(len(i[1]) for i in inline or [])
    if size > MAX_BYTES:
        return to, cc, None
    await _ensure_index()
    hid = str(uuid.uuid4())
    eids = sorted({e for a in head_addrs for e in h["emails"][str(a).strip().lower()]})
    await db[HOLD].insert_one({"hold_id": hid, "channel": "email", "fn": fn, "employee_ids": eids, "to": head_addrs, "subject": subject, "html": html, "caller": caller,
                               "attachments": [{"name": a[0], "b64": base64.b64encode(a[1]).decode(), "mime": a[2] if len(a) > 2 else "application/octet-stream"} for a in attachments or []],
                               "inline": [{"cid": i[0], "b64": base64.b64encode(i[1]).decode(), "kind": i[2] if len(i) > 2 else "png"} for i in inline or []],
                               "held_at": _now().isoformat(), "release_at": release_at().isoformat(), "status": "held"})
    to_now = [a for a in to or [] if a not in head_addrs]
    cc_now = [a for a in cc or [] if a not in head_addrs]
    if not to_now and cc_now:
        to_now, cc_now = cc_now, []
    return to_now, cc_now or None, hid


async def _send_mail(d: dict) -> dict:
    from routes.email_service import send_email, send_email_with_attachments
    atts = [(a["name"], base64.b64decode(a["b64"]), a["mime"]) for a in d.get("attachments") or []]
    if atts:
        return await send_email_with_attachments(d["to"], d["subject"], d["html"], atts)
    inline = [(i["cid"], base64.b64decode(i["b64"]), i["kind"]) for i in d.get("inline") or []]
    return await send_email(d["to"], d["subject"], d["html"], inline_images=inline or None)


def _state(r: dict) -> str:
    return "sent" if r.get("success") else "suppressed" if r.get("suppressed") else "failed"


def _mail_list_html(name: str, day: str, texts: list) -> str:
    items = "".join(f"<div style='border-left:3px solid #C04365;padding:8px 12px;margin:10px 0;background:#FDF2F5;white-space:pre-wrap'>{_html.escape(t)}</div>" for t in texts)
    return (f"<div style='font-family:Segoe UI,Arial,sans-serif;max-width:680px'><p>Dear {_html.escape(name)},</p>"
            f"<p>These messages were for you on Monday {day}. Store heads now get Monday's messages on Tuesday at 10:00 — on WhatsApp and here.</p>{items}"
            "<p style='color:#94A3B8;font-size:12px;margin-top:14px'>Nishka One</p></div>")


async def release_due(now: Optional[datetime] = None, force: bool = False) -> dict:
    """Send everything whose Tuesday 10:00 has come (force = everything held). Each item is claimed, so two servers never double-send."""
    from routes.email_service import send_email
    from routes.procurement_alerts import _contacts
    from routes.whatsapp_service import send_whatsapp_text
    await _ensure_index()
    now = now or _now()
    q = {"status": "held"} if force else {"status": "held", "release_at": {"$lte": now.isoformat()}}
    tok = _RELEASING.set(True)
    per, seen, done = {}, set(), {"whatsapp": 0, "email": 0, "duplicates": 0, "failed": 0, "copies": 0}
    try:
        while True:
            d = await db[HOLD].find_one_and_update(q, {"$set": {"status": "sending", "sending_at": _now().isoformat()}}, sort=[("held_at", 1)])
            if not d:
                break
            day = (datetime.fromisoformat(d["held_at"]) + UAE).strftime("%d/%m")
            try:
                if d["channel"] == "whatsapp":
                    key = (_digits(d["phone"]) or d["phone"], d["text"])
                    if key in seen:
                        res, st = {"success": True}, "duplicate"
                        done["duplicates"] += 1
                    else:
                        seen.add(key)
                        res = await send_whatsapp_text(d["phone"], d["text"], context=d.get("context") or {})
                        st = _state(res)
                        done["whatsapp"] += 1
                    for e in d["employee_ids"]:
                        per.setdefault(e, {"wa": [], "mail": [], "day": day})["wa"] += [] if st == "duplicate" else [d["text"]]
                else:
                    res = await _send_mail(d)
                    st = _state(res)
                    done["email"] += 1
                    for e in d["employee_ids"]:
                        per.setdefault(e, {"wa": [], "mail": [], "day": day})["mail"].append(d["subject"])
            except Exception as ex:  # noqa: BLE001
                res, st = {"error": str(ex)[:200]}, "failed"
            done["failed"] += 1 if st == "failed" else 0
            await db[HOLD].update_one({"hold_id": d["hold_id"]}, {"$set": {"status": st, "released_at": _now().isoformat(), "result": {k: str(v)[:200] for k, v in res.items()}},
                                                                  "$unset": {"attachments": "", "inline": "", "html": ""}})
        for p in await _contacts({"employee_id": {"$in": list(per)}}) if per else []:
            x = per[p["employee_id"]]
            if x["wa"] and p.get("email"):
                r = await send_email([p["email"]], f"[Nishka One] Your messages from Monday {x['day']}", _mail_list_html((p.get("name") or "").split(" ")[0].title(), x["day"], x["wa"]))
                done["copies"] += 1 if r.get("success") or r.get("suppressed") else 0
            if x["mail"] and p.get("mobile"):
                subj = " • ".join(dict.fromkeys(s.replace("[Nishka One] ", "") for s in x["mail"]))[:900]
                r = await send_whatsapp_text(p["mobile"], f"📧 Nishka One · Monday {x['day']} — these came to your e-mail: • {subj}",
                                             context={"module": "helpers.store_head_hold", "kind": "store_head_monday_mail_list", "employee_id": p["employee_id"]})
                done["copies"] += 1 if r.get("success") or r.get("suppressed") else 0
    finally:
        _RELEASING.reset(tok)
    if any(done.values()):
        logger.info("[store-head-hold] released %s", done)
    return done


async def tick() -> Optional[dict]:
    """Every minute from the scheduled-jobs loop: on any day but Monday, release what is due."""
    if is_monday():
        return None
    await _ensure_index()
    if not await db[HOLD].find_one({"status": "held", "release_at": {"$lte": _now().isoformat()}}, {"_id": 1}):
        return None
    return await release_due()
