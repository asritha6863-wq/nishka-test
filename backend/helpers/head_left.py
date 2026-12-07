"""pt.620 — a store's Director or Manager (as named in Branch Management) is marked as left → HR and 007 are told at once:
app bell + phone alert, WhatsApp and e-mail, naming the store(s) and what to do. Every way an employee is switched off calls
`kick` (employee edit, deactivate, Excel lists, Shared Mobiles). A QA account → only the QA admin's bell. Every alert is kept in
head_left_alerts."""
import asyncio
import html as _h
import logging
import uuid
from datetime import datetime, timezone
from typing import Iterable, Optional

from database import db

logger = logging.getLogger(__name__)
JAVEED = "007"
LOG = "head_left_alerts"
KIND = "store_head_left"
_BG: set = set()


def _and(items: list) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


async def posts_of(employee_id: str) -> list:
    """[{slot, store}] — the active stores that name this person as Director / Manager in Branch Management."""
    out = []
    async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1, "metadata": 1}).sort("value", 1):
        meta = m.get("metadata") or {}
        store = str(m.get("value") or meta.get("branch_id") or "").strip().upper()
        out += [{"slot": slot, "store": store} for key, slot in (("director_id", "Director"), ("manager_id", "Manager")) if str(meta.get(key) or "").strip() == employee_id]
    return out


async def people(qa: bool) -> list:
    """HR and 007 (for a QA account: the QA admin only)."""
    from helpers.admin_alerts import qa_admin_id
    from routes.procurement_alerts import _contacts
    if qa:
        return await _contacts({"employee_id": qa_admin_id()})
    return await _contacts({"$or": [{"role": "hr"}, {"employee_id": JAVEED}], "is_test_account": {"$ne": True}})


def texts(person: dict, posts: list, actor: Optional[dict] = None) -> dict:
    from helpers.date_fmt import fmt_ddmmyyyy_hhmm
    from routes.procurement_alerts import _base_url
    who = f"{person.get('name') or 'Employee'} ({person['employee_id']})"
    slots = list(dict.fromkeys(p["slot"] for p in posts))
    of = {s: _and([p["store"] for p in posts if p["slot"] == s]) for s in slots}
    stores = list(dict.fromkeys(p["store"] for p in posts))
    when = fmt_ddmmyyyy_hhmm(datetime.now(timezone.utc)) + " UAE"
    by = f" by {actor['name']}" if (actor or {}).get("name") else ""
    todo = "Choose " + _and([f"a new {s} for {of[s]}" for s in slots]) + " in the Admin Portal → Branch Management."
    title = f"Store head has left — {_and(stores)}"
    message = f"{who}, named in Branch Management as " + _and([f"{s} of {of[s]}" for s in slots]) + f", was marked as left on {when}{by}. {todo}"
    link = f"{_base_url()}/api/portal?page=branches"
    rows = "".join(f"<tr><td style='padding:6px 10px;color:#6B7280;font-size:13px;white-space:nowrap'>{k}</td><td style='padding:6px 10px;font-size:13px;font-weight:600;color:#111827'>{_h.escape(v)}</td></tr>"
                   for k, v in (("Who left", who), ("Post", _and([f"{s} of {of[s]}" for s in slots])), ("Marked as left", when + by), ("To do", todo)))
    html = f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:560px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:#B91C1C;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">Nishka One · Branch Management</div>
    <div style="padding:20px">
      <h2 style="margin:0 0 6px;font-size:18px">{_h.escape(title)}</h2>
      <p style="margin:0 0 14px;font-size:14px;color:#374151">Until a new head is chosen, the store's approvals, reports and reminders still point to this person.</p>
      <table style="border-collapse:collapse;width:100%;background:#F9FAFB;border-radius:10px">{rows}</table>
      <p style="margin:18px 0 0"><a href="{link}" style="display:inline-block;background:#B91C1C;color:#fff;text-decoration:none;font-weight:700;padding:11px 18px;border-radius:999px;font-size:14px">Open Branch Management</a></p>
      <p style="margin:14px 0 0;font-size:11px;color:#9CA3AF">Automated notification from Nishka One — please do not reply.</p>
    </div></div></body></html>"""
    return {"title": title, "message": message, "wa": f"⚠ {title}\n{message}\n{link}", "subject": f"[Nishka One] {title}", "html": html}


def _state(r: dict) -> str:
    return "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason')}"


async def tell(person: dict, posts: list, actor: Optional[dict] = None) -> dict:
    """Send the alert for one person → the record of who was told and how."""
    from helpers.notifications import create_notification
    from routes.email_service import send_email
    from routes.whatsapp_service import send_whatsapp_text
    qa, t, rows, mobiles, mails = bool(person.get("is_test_account")), texts(person, posts, actor), [], set(), set()
    for p in await people(qa):
        row = {"employee_id": p["employee_id"], "name": p.get("name"), "inapp": "sent", "whatsapp": None, "email": None}
        try:
            await create_notification(title=t["title"], message=t["message"], notification_type=KIND, recipient_employee_id=p["employee_id"],
                                      reference_type="branch", reference_id=posts[0]["store"])
        except Exception as e:  # noqa: BLE001
            row["inapp"] = f"failed: {e}"
        if not qa and p.get("mobile") and p["mobile"] not in mobiles:   # one message per number / address
            mobiles.add(p["mobile"])
            try:
                row["whatsapp"] = _state(await send_whatsapp_text(p["mobile"], t["wa"], context={"module": "helpers.head_left", "kind": KIND, "employee_id": p["employee_id"]}))
            except Exception as e:  # noqa: BLE001
                row["whatsapp"] = f"failed: {e}"
        if not qa and p.get("email") and p["email"] not in mails:
            mails.add(p["email"])
            try:
                row["email"] = _state(await send_email([p["email"]], t["subject"], t["html"]))
            except Exception as e:  # noqa: BLE001
                row["email"] = f"failed: {e}"
        rows.append(row)
    return {"id": uuid.uuid4().hex, "employee_id": person["employee_id"], "name": person.get("name") or "", "posts": posts, "title": t["title"], "message": t["message"],
            "by": str((actor or {}).get("employee_id") or ""), "by_name": (actor or {}).get("name") or "", "qa": qa, "rows": rows, "at": datetime.now(timezone.utc).isoformat()}


async def notify(employee_ids: Iterable, actor: Optional[dict] = None) -> list:
    """One alert for every person in `employee_ids` who is switched off now and is still named as a store's Director / Manager."""
    out = []
    for eid in dict.fromkeys(str(i or "").strip() for i in employee_ids or []):
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1, "status": 1, "is_test_account": 1}) if eid else None
        if not u or (u.get("is_active") is not False and (u.get("status") or "") != "inactive"):
            continue
        posts = await posts_of(eid)
        if not posts:
            continue
        rec = await tell(u, posts, actor)
        await db[LOG].insert_one(dict(rec))
        logger.info("[head-left] %s (%s) → %s", u.get("name"), eid, [(r["employee_id"], r["inapp"], r["whatsapp"], r["email"]) for r in rec["rows"]])
        out.append(rec)
    return out


def kick(employee_ids: Iterable, actor: Optional[dict] = None) -> None:
    """Fire-and-forget after a switch-off: the save answers at once."""
    ids = [str(i) for i in employee_ids or [] if str(i or "").strip()]
    if not ids:
        return
    who = {"employee_id": str((actor or {}).get("employee_id") or ""), "name": (actor or {}).get("name") or ""}

    async def run():
        try:
            await notify(ids, who)
        except Exception as e:  # noqa: BLE001
            logger.warning("[head-left] %s failed: %s", ids[:10], e)
    t = asyncio.get_event_loop().create_task(run())
    _BG.add(t)
    t.add_done_callback(_BG.discard)
