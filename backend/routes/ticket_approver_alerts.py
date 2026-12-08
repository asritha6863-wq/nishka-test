"""pt.625 — a ticket waiting for approval: what its approver was sent (WhatsApp / e-mail / app bell, when, did it go) · an app note
to the person who raised it when WhatsApp or the e-mail could not go · once after deploy: the approval e-mail goes to every
approver (owner's choice 08/12/2026; the switch stays in the portal) + one fresh e-mail for the tickets waiting now."""
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from database import db

logger = logging.getLogger(__name__)
UAE = timedelta(hours=4)
WHAT = {"first": "When the ticket reached them", "again": "Asked again", "resend": "Link sent again", "reminder": "Automatic e-mail reminder", "last": "Last time they were asked"}
FLAG_SCOPE, FLAG_MAIL = "pt625_approval_mail_everyone", "pt625_mail_waiting_approvers"


def _live() -> bool:
    """False on a preview pod: it signs links with another secret and must not write to people from a copy of the data."""
    return os.environ.get("SAFETY_MODE", "false").strip().lower() not in ("true", "1", "yes")


def _utc(v) -> Optional[datetime]:
    if not v:
        return None
    if isinstance(v, str):
        v = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return v if v.tzinfo else v.replace(tzinfo=timezone.utc)


def _iso(v) -> Optional[str]:
    d = _utc(v)
    return d.isoformat() if d else None


def say(raw) -> dict:
    """One channel's result in plain words: ok True (went) / False (did not go) / None (not tried)."""
    from routes.whatsapp_delivery import plain_reason
    v = str(raw or "")
    if not v:
        return {"ok": None, "text": "Not sent"}
    if v == "sent":
        return {"ok": True, "text": "Sent"}
    if v == "already sent once":
        return {"ok": None, "text": "Not sent again — WhatsApp goes once per ticket"}
    if v == "no mobile":
        return {"ok": False, "text": "No mobile number on their profile"}
    if v == "no email":
        return {"ok": False, "text": "No e-mail address on their profile"}
    if v.startswith("same ") and v.endswith("sent once"):   # procurement: two staff records share one number / address
        return {"ok": True, "text": "Sent once — " + v.split(" — ")[0]}
    if v.startswith("suppressed"):
        return {"ok": None, "text": "Held back — not sent"}
    if v.startswith("failed"):
        return {"ok": False, "text": "Failed — " + plain_reason(v.split(":", 1)[-1].strip() or "failed")}
    return {"ok": None, "text": v}


def _entries(r: Optional[dict]) -> list:
    """The kept log; an ask from before pt.625 has only its last result (+ the last reminder)."""
    if not r:
        return []
    if r.get("log"):
        return list(r["log"])
    last = r.get("last") or {}
    out = [{"at": r.get("asked_at") or r.get("first_at"), "why": "first" if _utc(r.get("asked_at")) == _utc(r.get("first_at")) else "last", "whatsapp": last.get("whatsapp"), "email": last.get("email")}]
    lr = r.get("last_reminder") or {}
    if lr.get("at"):
        out.append({"at": lr["at"], "why": "reminder", "n": r.get("reminders"), "email": lr.get("email")})
    return [e for e in out if e.get("at")]


def _person(eid: str, name: str, r: Optional[dict], bells: list, mornings: list, what: Optional[dict] = None, reminders: bool = True) -> dict:
    rows, labels = [], what or WHAT
    for e in _entries(r)[-8:]:
        at, reminder = _utc(e["at"]), e.get("why") == "reminder"
        if e.get("bell"):
            bell = {"ok": True, "text": "Sent"} if e["bell"] == "sent" else {"ok": False, "text": "Failed"}
        elif reminder:
            bell = None
        else:
            hit = any(abs((_utc(n["created_at"]) - at).total_seconds()) <= 180 for n in bells)
            bell = {"ok": True, "text": "Sent"} if hit else {"ok": None, "text": "No record"}
        rows.append({"at": at.isoformat(), "what": labels.get(e.get("why"), "Asked") + (f" #{e['n']}" if reminder and e.get("n") else ""),
                     "whatsapp": None if reminder else say(e.get("whatsapp")), "email": say(e.get("email")), "bell": bell})
    went = [lbl for k, lbl in (("whatsapp", "WhatsApp"), ("email", "e-mail"), ("bell", "the app bell")) if any((x.get(k) or {}).get("ok") for x in rows)]
    last_try = next((x for x in reversed(rows) if x["whatsapp"] is not None), None) or {}
    bad = [f"{lbl}: {last_try[k]['text'][0].lower() + last_try[k]['text'][1:]}" for k, lbl in (("whatsapp", "WhatsApp"), ("email", "e-mail")) if (last_try.get(k) or {}).get("ok") is False]
    reached = "WhatsApp" in went or "e-mail" in went
    first = (str(name or "").split() or ["the approver"])[0].title()
    if not rows:
        head = f"No alert is on record for {first} — use “Resend approval link” so they get it now"
    else:
        told = went[0] if len(went) == 1 else ", ".join(went[:-1]) + " and " + went[-1] if went else ""
        head = (f"{first} was told by {told}" if reached else f"Only the app bell reached {first}" if went else f"Nothing reached {first}") + (" — " + "; ".join(bad) if bad else "")
    base = _utc((r or {}).get("email_at") or (r or {}).get("asked_at") or (r or {}).get("first_at"))
    on = bool(r) and r.get("mail") is not False and base is not None
    due = base + timedelta(hours=48) if on else None
    b = bells[-1] if bells else None
    return {"employee_id": eid, "name": name or eid, "ok": reached, "headline": head, "rows": rows,
            "bell": {"count": len(bells), "last_at": _iso(b["created_at"]), "opened": bool(b.get("is_read"))} if b else None,
            "reminders": {"on": on, "sent": int((r or {}).get("reminders") or 0), "next_after": due.isoformat() if due else None} if reminders else None,
            "requester": {"at": _iso(r["req_told_at"]), "whatsapp": say(r.get("req_told_wa"))} if (r or {}).get("req_told_at") else None,   # pt.626
            "mornings": mornings[:7]}


async def told(ticket: dict) -> Optional[dict]:
    """What everybody this ticket is waiting for was sent — shown on the ticket while it waits for approval."""
    tid = ticket.get("ticket_id")
    ids = [str(x) for x in (ticket.get("pending_approval_ids") or [ticket.get("pending_approval_by")]) if x]
    if ticket.get("status") != "pending_approval" or not tid or not ids:
        return None
    reqs = {r["employee_id"]: r async for r in db.approval_requests.find({"kind": "ticket", "ref": tid, "employee_id": {"$in": ids}}, {"_id": 0})}
    names = {u["employee_id"]: u.get("name") async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1})}
    bells: dict = {}
    async for n in db.notifications.find({"recipient_employee_id": {"$in": ids}, "notification_type": "ticket_approval_needed", "reference_id": tid},
                                         {"_id": 0, "recipient_employee_id": 1, "created_at": 1, "is_read": 1}).sort("created_at", 1):
        bells.setdefault(n["recipient_employee_id"], []).append(n)
    starts = [_utc(r.get("first_at")) for r in reqs.values() if r.get("first_at")]
    mornings: dict = {}
    if starts:   # the 10:00 morning WhatsApp list (everything waiting for a person) — the days it went since this ticket reached them
        day0 = (min(starts) + UAE).date().isoformat()
        async for d in db.approval_digest_log.find({"day": {"$gte": day0}, "recipients.employee_id": {"$in": ids}}, {"_id": 0, "day": 1, "recipients": 1}).sort("day", -1).limit(14):
            for rc in d.get("recipients") or []:
                eid = str(rc.get("employee_id") or "")
                first_at = _utc((reqs.get(eid) or {}).get("first_at"))
                if eid in ids and first_at and d["day"] >= (first_at + UAE).date().isoformat():
                    y, m, dd = d["day"].split("-")
                    mornings.setdefault(eid, []).append({"day": f"{dd}/{m}/{y}", **say(rc.get("whatsapp"))})
    from routes.ticket_escalation import engine_settings
    return {"people": [_person(e, names.get(e) or (ticket.get("pending_approval_by_name") if e == str(ticket.get("pending_approval_by")) else "") or e,
                               reqs.get(e), bells.get(e, []), mornings.get(e, [])) for e in ids],
            "mail_to": (await engine_settings()).get("approval_email_scope")}


def problems(row: dict) -> list:
    """[(channel, why)] — WhatsApp / e-mail that was tried for the approver and did not go."""
    out = []
    for key, label in (("whatsapp", "WhatsApp"), ("email", "e-mail")):
        res = say(row.get(key))
        if res["ok"] is False:
            out.append((label, res["text"][0].lower() + res["text"][1:]))
    return out


async def requester_note(ticket: dict, approver_id: str, row: dict) -> Optional[dict]:
    """An app note + WhatsApp (pt.626) to the person who raised the ticket when WhatsApp or the e-mail to the approver could
    not go — once per ticket + approver + reason (asking again with the same problem stays quiet)."""
    from routes import approval_engine
    from routes.ticket_escalation import _ping, ticket_link
    bad = problems(row or {})
    tid, req = ticket.get("ticket_id"), str(ticket.get("created_by") or "")
    if not bad or (row or {}).get("skipped") or not tid or not req or req == str(approver_id):
        return None
    key = approval_engine._key("ticket", str(tid), "", str(approver_id))
    ask = await db[approval_engine.REQS].find_one({"key": key}, {"_id": 0, "req_told": 1, "log": 1}) or {}
    known, now_bad = list(ask.get("req_told") or []), [f"{c}: {w}" for c, w in bad]
    if all(x in known for x in now_bad):
        return None
    await db[approval_engine.REQS].update_one({"key": key}, {"$set": {"req_told": known + [x for x in now_bad if x not in known], "req_told_at": datetime.now(timezone.utc)}})
    name = row.get("name") or str(approver_id)
    went = [label for k, label in (("whatsapp", "WhatsApp"), ("email", "e-mail")) if row.get(k) == "sent" or any(e.get(k) == "sent" for e in ask.get("log") or [])]
    title = f"⚠ {(name.split() or [name])[0].title()} could not be reached by {' or '.join(c for c, _ in bad)} · {tid}"
    lead = (f"Your ticket '{ticket.get('title')}' waits for {name}'s approval, but {'; '.join(f'{c} — {w}' for c, w in bad)}. "
            + (f"They did get it by {' and '.join(went)} and the app bell." if went else "Only the app bell reached them — please remind them yourself.")
            + " HR can correct the contact details on their profile.")
    out = await _ping(req, title[:80], lead[:400], f"{title} | {lead} | Open: {ticket_link(tid)}", "ticket_approver_not_reached", tid, whatsapp=True)
    await db[approval_engine.REQS].update_one({"key": key}, {"$set": {"req_told_wa": (out or {}).get("whatsapp")}})
    return out


async def bell_actions(notes: list, eid: str) -> None:
    """pt.626 — Approve / Reject straight from the bell: the newest 'approval needed' note of a ticket that still waits for this
    person gets `can_decide`; a note whose ticket was decided (or moved on) says what happened instead."""
    from routes.ticket_escalation import _ddmm_date
    rows = [n for n in notes if n.get("notification_type") == "ticket_approval_needed" and n.get("reference_id") and not n.get("action_done")]
    if not rows:
        return
    tickets = {t["ticket_id"]: t async for t in db.tickets.find({"ticket_id": {"$in": list({n["reference_id"] for n in rows})}},
               {"_id": 0, "ticket_id": 1, "status": 1, "pending_approval_by": 1, "pending_approval_ids": 1, "pending_approval_by_name": 1, "approved_by_name": 1, "approved_at": 1})}
    offered = set()
    for n in rows:   # newest first
        t = tickets.get(n["reference_id"])
        if not t:
            n["action_done"], n["action_label"] = True, "This ticket no longer exists"
        elif t.get("status") == "pending_approval" and str(eid) in [str(x) for x in (t.get("pending_approval_ids") or [t.get("pending_approval_by")]) if x]:
            n["can_decide"] = t["ticket_id"] not in offered
            offered.add(t["ticket_id"])
        elif t.get("status") == "pending_approval":
            n["action_done"], n["action_label"] = True, f"Now waiting for {t.get('pending_approval_by_name') or 'the next approver'}"
        elif t.get("status") == "rejected" or t.get("approved_at"):
            by, on = t.get("approved_by_name") or "", _ddmm_date(_utc(t.get("approved_at")))
            n["action_done"], n["action_label"] = True, ("Rejected" if t.get("status") == "rejected" else "Approved") + (f" by {by}" if by else "") + (f" on {on}" if on else "")
        else:
            n["action_done"], n["action_label"] = True, "No longer waiting for approval"


async def mail_waiting_once(now: Optional[datetime] = None) -> dict:
    """Once, on the live server. (1) The owner's choice: the approval e-mail goes to every approver. (2) 10:00–19:00 UAE, not
    Sunday: every approver of a ticket waiting now who was asked without the e-mail gets one, with the buttons (the bell too)."""
    from pymongo.errors import DuplicateKeyError
    from routes import approval_engine
    from routes.ticket_escalation import SETTINGS_COL, _ddmm_date, notify_approver
    if not _live():
        return {"skipped": "preview"}
    at = now or datetime.now(timezone.utc)
    out: dict = {}
    try:
        await db.proc_flags.insert_one({"_id": FLAG_SCOPE, "at": at.isoformat()})
        await db[SETTINGS_COL].update_one({"key": "main"}, {"$set": {"approval_email_scope": "everyone", "updated_at": at.isoformat(),
                                                                    "updated_by": "007 (owner choice pt.625: approval e-mail to every approver)"}}, upsert=True)
        out["scope"] = "everyone"
    except DuplicateKeyError:
        pass
    u = at + UAE
    if u.weekday() == 6 or not 10 <= u.hour < 19:
        return {**out, "skipped": "outside 10:00–19:00 UAE / Sunday"}
    try:
        await db.proc_flags.insert_one({"_id": FLAG_MAIL, "at": at.isoformat()})
    except DuplicateKeyError:
        return out
    rows = []
    for t in await db.tickets.find({"status": "pending_approval", "is_test": {"$ne": True}}, {"_id": 0, "attachments": 0, "setup_checklist": 0}).to_list(500):
        for who in [str(x) for x in (t.get("pending_approval_ids") or [t.get("pending_approval_by")]) if x]:
            prev = await db[approval_engine.REQS].find_one({"key": approval_engine._key("ticket", t["ticket_id"], "", who)}, {"_id": 0, "mail": 1, "key": 1}) or {}
            if prev and prev.get("mail") is not False:   # already gets the e-mail and its 48-hour reminders
                continue
            lead = (f"{t.get('created_by_name')} raised '{t.get('title')}' on {_ddmm_date(_utc(t.get('created_at')))} — it is still waiting for your approval "
                    f"before {t.get('routed_to_department') or 'IT'} picks it up.")
            try:
                rows += [{**r, "ticket_id": t["ticket_id"]} for r in await notify_approver({**t, "pending_approval_by": who}, who, lead=lead)]
            except Exception as e:  # noqa: BLE001
                rows.append({"ticket_id": t["ticket_id"], "employee_id": who, "error": str(e)})
    await db.proc_flags.update_one({"_id": FLAG_MAIL}, {"$set": {"rows": rows}})
    return {**out, "sent": sum(1 for r in rows if r.get("email") == "sent"), "rows": rows}
