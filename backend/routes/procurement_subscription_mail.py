"""pt.646 — the seller's invoice, forwarded by e-mail to the Nishka One mailbox, attaches itself to the subscription's bill.
Accepted from the e-mail addresses on file of the person responsible, Procurement and Finance (the shared Accounts / SCM
mailboxes included). The subscription is found by its number (SUB-2026-0003) or its bill's number (PR-…) anywhere in the
mail — else by the seller's / the subscription's name in an invoice mail, when exactly one subscription fits.
The files join the bill of the current period. No bill yet: they wait on the subscription and join the bill when it is
raised — or, where the subscription says so, the forwarded invoice raises the bill. The sender always gets an answer.
Called by the inbox poller (routes/procurement_inbox.py) for each new mail; None = not a subscription invoice."""
import logging
import re
from typing import Optional

from fastapi import HTTPException

from database import db
from helpers import supplier_same as same
from routes import procurement_subscriptions as subs

logger = logging.getLogger(__name__)
SUB_RX = re.compile(r"\bSUB[\s\-–]*(20\d{2})[\s\-–/]+(\d{1,6})\b", re.I)
PR_RX = re.compile(r"\bPR[\s\-–]*(20\d{2})[\s\-–/]+(\d{1,6})\b", re.I)
INVOICE_WORD = re.compile(r"\b(invoice|receipt|bill(ing|ed)?|payment|renew(al|ed|s)?|subscription|charged?)\b", re.I)
OURS_RX = re.compile(r"\[Nishka One\]", re.I)   # an answer to one of the app's own mails
INVOICE_EXT = {"pdf", "jpg", "jpeg", "png", "webp", "heic", "heif"}
MIN_PICTURE = 20 * 1024   # smaller pictures are logos / signatures
MAX_FILES = 5
MAIL_FIELDS = ("work_email", "email", "personal_email")
TONE = "#0F6E9E"


def numbers(rx, prefix: str, text: str) -> list:
    return list(dict.fromkeys(f"{prefix}-{y}-{int(n):04d}" for y, n in rx.findall(text or "")))


async def context() -> dict:
    """Read once per inbox pass: every staff e-mail address on file, and whether any subscription is running."""
    addresses = set()
    async for u in db.users.find({"is_active": {"$ne": False}}, {"_id": 0, **{k: 1 for k in MAIL_FIELDS}}):
        addresses |= {str(u[k]).strip().lower() for k in MAIL_FIELDS if u.get(k)}
    return {"addresses": addresses, "running": await db[subs.COLL].count_documents({"ended_at": None})}


def maybe(ctx: dict, sender: str, subject: str, text: str, has_files: bool) -> bool:
    """Worth a closer look: from a staff address, and it names a subscription or carries a file while subscriptions run."""
    return (sender or "").strip().lower() in ctx["addresses"] and bool(SUB_RX.search(f"{subject}\n{(text or '')[:8000]}") or (has_files and ctx["running"]))


def by_name(hay: str, rows: list) -> list:
    """The subscriptions whose seller or own name is written in the mail."""
    flat = re.sub(r"[^a-z0-9]", "", hay.lower())
    return [s for s in rows if any(len(k) >= 4 and k in flat for k in {same.name_key(s.get("supplier_name")), same.name_key(s.get("name"))})]


def _is_invoice_file(f: dict) -> bool:
    ext = (f.get("name") or "").rsplit(".", 1)[-1].lower() if "." in (f.get("name") or "") else ""
    size = len(f.get("data") or b"")
    return ext in INVOICE_EXT and 0 < size <= 10 * 1024 * 1024 and (ext == "pdf" or size >= MIN_PICTURE)


async def _reply(to: str, head: str, lead: str, facts: Optional[list] = None, link: str = "", cta: str = "Open Subscriptions") -> None:
    try:
        from routes import procurement_alerts as alerts
        from routes.email_service import send_email
        await send_email([to], f"[Nishka One] {head}", alerts._html(head, lead, facts or [], cta, link or subs._page_link(), TONE))
    except Exception as e:  # noqa: BLE001 — the answer is a courtesy; the invoice itself is already handled
        logger.warning("[sub-invoice] answer to %s failed: %s", to, e)


async def _current_bill(sub: dict, month: str) -> Optional[dict]:
    """The live bill of the period that `month` falls in (monthly: this month's; quarterly / yearly: the one still running)."""
    first = subs._ym(subs._idx(month) - subs._step(sub) + 1)
    return await db.proc_requisitions.find_one({"subscription_id": sub["sub_id"], "status": {"$nin": list(subs.DEAD)}, "sub_month": {"$gte": first, "$lte": month}},
                                               {"_id": 0, "history": 0}, sort=[("sub_month", -1), ("created_at", -1)])


async def handle_invoice_mail(mail: dict, fetch) -> Optional[dict]:
    """mail = {subject, sender, sender_name, text (the whole body, the forwarded part included), has_attachments};
    fetch() → [{name, content_type, data}], called only once the mail is known to be for a subscription."""
    from routes import procurement_catalog as catalog
    from routes.procurement import POST_APPROVAL, PR_STAGES, scoped_actor
    from routes.travel_hotel_inbox import SKIP_RX, SKIP_SENDER
    subject, sender = (mail.get("subject") or "").strip(), (mail.get("sender") or "").strip().lower()
    hay, has_files = f"{subject}\n{(mail.get('text') or '')[:20000]}", bool(mail.get("has_attachments"))
    if not sender or SKIP_RX.search(subject) or SKIP_SENDER.search(sender):
        return None
    sub_nums, pr_nums = numbers(SUB_RX, "SUB", hay), numbers(PR_RX, "PR", hay)
    if not (sub_nums or has_files) or (not has_files and OURS_RX.search(subject)):
        return None
    rx = {"$regex": f"^{re.escape(sender)}$", "$options": "i"}
    people = await db.users.find({"is_active": {"$ne": False}, "$or": [{k: rx} for k in MAIL_FIELDS]}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1, "is_admin": 1}).to_list(50)
    if not people:
        return None
    actors = [await scoped_actor(dict(u)) for u in people]   # (person, settings, what they may do in Procurement)
    settings = actors[0][1]

    # ── which subscription ──
    sub, pr = None, None
    if pr_nums:
        pr = await db.proc_requisitions.find_one({"number": {"$in": pr_nums}, "subscription_id": {"$nin": [None, ""]}}, {"_id": 0, "history": 0})
        sub = await db[subs.COLL].find_one({"sub_id": pr["subscription_id"]}, {"_id": 0}) if pr else None
    if not sub and sub_nums:
        sub = await db[subs.COLL].find_one({"number": {"$in": sub_nums}}, {"_id": 0})
        if not sub:
            await _reply(sender, f"Subscription {sub_nums[0]} was not found", f"Your mail “{subject[:120]}” names {sub_nums[0]}, but there is no subscription with that number. "
                         "Check the number on the Subscriptions page and forward the invoice again.")
            return {"status": "sub_invoice_unknown", "numbers": sub_nums}
    if not sub:
        if not (has_files and INVOICE_WORD.search(hay)):
            return None
        q: dict = {"ended_at": None, "supplier_name": {"$nin": ["", None]}}
        if not any(subs._manage(c) for _a, _s, c in actors):   # not Procurement / Finance: only the subscriptions in their own name
            ids = [a["employee_id"] for a, _s, _c in actors]
            q["$or"] = [{"owner.employee_id": {"$in": ids}}, {"created_by.employee_id": {"$in": ids}}]
        hits = by_name(hay, await db[subs.COLL].find(q, {"_id": 0}).to_list(1000))
        if not hits:
            return None
        if len(hits) > 1:
            await _reply(sender, "Which subscription is this invoice for?", f"Your mail “{subject[:120]}” fits more than one subscription, so nothing was attached. "
                         "Forward it again with the subscription's number in the subject.", [(s["number"], f"{s['name']} · {s.get('supplier_name') or '—'}") for s in hits[:8]])
            return {"status": "sub_invoice_unclear", "candidates": [s["number"] for s in hits]}
        sub = hits[0]

    # ── may this sender do it ── the same rule as on the page: the person responsible, Procurement, Finance (admins)
    who = next((a for a, _s, _c in actors if subs._mine(sub, a)), None) or next((a for a, _s, c in actors if subs._manage(c)), None)
    base = {"subscription": sub["number"], "from": sender}
    if not who:
        await db[subs.COLL].update_one({"sub_id": sub["sub_id"]}, subs._hist({"employee_id": "email", "name": sender}, "invoice_refused",
                                                                              f"Invoice e-mail from {sender} not attached — only the person responsible, Procurement or Finance can forward it"))
        await _reply(sender, f"Invoice not attached · {sub['name']}", f"Only {sub['owner'].get('name') or 'the person responsible'}, Procurement or Finance can forward the invoice for "
                     f"{sub['name']} ({sub['number']}). Please pass it to one of them.")
        return {"status": "sub_invoice_refused", **base}
    by = subs._who(who) if len(people) == 1 else {"employee_id": "email", "name": f"{sender} (shared mailbox)"}
    files = [f for f in (await fetch() if has_files else []) if _is_invoice_file(f)][:MAX_FILES]
    if not files:
        await _reply(sender, f"No invoice file found · {sub['name']}", f"Your mail for {sub['name']} ({sub['number']}) had no PDF or photo attached, so nothing was added. "
                     "Forward the seller's e-mail again with the invoice attached (PDF, JPG or PNG).")
        return {"status": "sub_invoice_no_file", **base}

    # ── which bill ── the one named, else the bill of the current period, else (if the subscription says so) raise it now
    month, raised, kept_why = subs._month(subs._today()), False, ""
    bill = pr if pr and pr.get("status") not in subs.DEAD else await _current_bill(sub, month)
    if bill and bill.get("status") not in ("draft", *PR_STAGES, *POST_APPROVAL):
        await _reply(sender, f"Invoice not attached · {bill['number']} is closed", f"{bill['number']} — the bill of {sub['name']} ({sub['number']}) — is already closed, so files can no longer be added to it. "
                     "Ask Finance if the invoice still has to be put on record.", link=_bill_link(bill))
        return {"status": "sub_invoice_closed", "bill": bill["number"], **base}
    if not bill and sub.get("ended_at"):
        await _reply(sender, f"Invoice not attached · {sub['name']} has ended", f"{sub['name']} ({sub['number']}) has ended and has no open bill. Re-open it on the Subscriptions page if it is still being paid.")
        return {"status": "sub_invoice_ended", **base}
    if not bill and (sub.get("on_invoice") or "wait") == "raise":
        try:
            bill, raised = await subs.raise_bill(sub, by=by, settings=settings, how="invoice"), True
        except HTTPException as e:   # paused, not a bill month, being raised … → the invoice waits
            kept_why = str(e.detail)
    try:
        stored = [await catalog.store_bytes(f["data"], f["name"], f.get("content_type") or "application/octet-stream", by, bill["pr_id"] if bill else None, kind="invoice") for f in files]
    except HTTPException as e:
        await _reply(sender, f"Invoice not saved · {sub['name']}", f"The invoice for {sub['name']} ({sub['number']}) could not be stored ({e.detail}). Please attach it on the bill in Nishka One.")
        return {"status": "sub_invoice_error", "error": str(e.detail)[:200], **base}
    names = ", ".join(f["name"] for f in stored)
    facts = [("Subscription", f"{sub['name']} ({sub['number']})"), ("Paid to", sub.get("supplier_name") or "—"), ("Invoice", names)]
    if bill:
        await subs.attach_files(bill, stored, by, f"Seller's invoice forwarded by e-mail from {sender}: {names}")
        await db[subs.COLL].update_one({"sub_id": sub["sub_id"]}, subs._hist(by, "invoice_attached", f"{bill['number']} · {names} · forwarded by e-mail from {sender}"))
        head = f"Invoice attached · {sub['name']} · {bill['number']}"
        lead = (f"The seller's invoice you forwarded raised {bill['number']} — the {subs._label(bill['sub_month'])} bill of {sub['name']} — and is attached to it. It is now with the approvers."
                if raised else f"The seller's invoice you forwarded is attached to {bill['number']} — the {subs._label(bill['sub_month'])} bill of {sub['name']}.")
        await _reply(sender, head, lead, [*facts, ("Bill", bill["number"])], link=_bill_link(bill), cta="Open the bill")
    else:
        await db.proc_files.update_many({"file_id": {"$in": [f["file_id"] for f in stored]}}, {"$set": {"subscription_id": sub["sub_id"], "waiting_for_bill": True}})
        await db[subs.COLL].update_one({"sub_id": sub["sub_id"]}, subs._hist(by, "invoice_kept", f"{names} · forwarded by e-mail from {sender} — waits for the next bill" + (f" ({kept_why})" if kept_why else "")))
        head = f"Invoice kept · {sub['name']}"
        lead = (f"{sub['name']} ({sub['number']}) has no bill for this period yet, so the invoice is kept with the subscription and joins the bill by itself as soon as it is raised."
                + (f" It could not be raised now: {kept_why}." if kept_why else ""))
        await _reply(sender, head, lead, facts)
    await _tell_owner(sub, settings, people, head, bill)
    return {"status": "sub_invoice_raised" if raised else "sub_invoice_attached" if bill else "sub_invoice_kept", "bill": bill["number"] if bill else None, "files": [f["name"] for f in stored], **base}


def _bill_link(bill: dict) -> str:
    from routes import procurement_alerts as alerts
    return alerts.pr_link(bill["pr_id"])


async def _tell_owner(sub: dict, settings: dict, senders: list, head: str, bill: Optional[dict]) -> None:
    """A quiet in-app note for the person responsible when someone else forwarded the invoice."""
    owner_id = str((sub.get("owner") or {}).get("employee_id") or "")
    if not owner_id or any(str(p.get("employee_id")) == owner_id for p in senders):
        return
    try:
        from routes import procurement_alerts as alerts
        people = await alerts._contacts({"employee_id": owner_id}, active_only=False)
        target = bill or {"pr_id": sub["sub_id"], "number": sub["number"], "branch": sub.get("branch"), "status": "subscription", "requested_by": sub["owner"]}
        if people:
            await alerts._dispatch(kind="subscription_invoice", pr=target, people=people, wa_text=head, subject=f"[Nishka One] {head}", html="", settings=settings, notif_title=head[:80],
                                   notif_type="procurement", stage="subscription", ref=None if bill else ("procurement", "subscriptions"), inapp_only=True)
    except Exception as e:  # noqa: BLE001
        logger.warning("[sub-invoice] note to the person responsible failed: %s", e)
