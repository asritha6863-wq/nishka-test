"""pt.516 — supplier replies to a purchase order, read from the Nishka One mailbox (same Microsoft Graph app as the travel inbox).
Every 3 minutes the inbox is listed since the last cursor. A mail from outside the company that names a PO number (PO-YYYY-NNNN) is
read — only the new part of the mail (Graph `uniqueBody`, the quoted thread is dropped). The AI reads every reply (confirmation /
query / other + promised delivery date + one-line summary); keywords are only the fallback when the AI is unavailable.
A confirmation or query is recorded on the PO exactly like the one-tap page and the buyer side (PO creator, requester, Vibin, the PO
team) gets WhatsApp + e-mail. pt.519 — a reply asking for a "statement" gets the payment statement PDF back by e-mail (supplier's own
address / company domain only, once per 6 h). Read-only — nothing is moved or marked; each message is processed once (unique index)."""
import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["Procurement supplier inbox"])

STATE = "proc_inbox_state"
SEEN = "proc_inbox_seen"
POLL_SEC = 180
FIRST_LOOKBACK_DAYS = 7   # pt.582 — the very first pass after the mailbox is connected also reads the last week's replies (e.g. Prime Fit, 23/11)
OPEN = ("issued", "partially_received", "billed")   # pt.563 — bill PO acceptance by e-mail reply
PO_RX = re.compile(r"\bP\.?O\.?[\s#:\-–]*(IMP[\s\-–]*)?(20\d{2})[\s\-–/]+(\d{1,6})\b", re.I)   # pt.554 — PO-IMP-2026-0001 too
CONFIRM_RX = re.compile(r"\b(confirm(ed|s|ing)?|accept(ed|ing)?|acknowledg(e|ed|ing)|noted|well received|received (the|your)?\s*(po|order|purchase order)|"
                        r"will (deliver|dispatch|supply|arrange|send)|go ahead|proceed(ing)?|order is (ok|fine)|ok(ay)?)\b", re.I)
QUERY_RX = re.compile(r"(\?|\b(query|queries|clarif\w*|question|unable|cannot|can ?not|can't|not (possible|available|accept\w*|confirm\w*)|out of stock|"
                      r"revis\w*|chang(e|es|ed)|amend\w*|discrepanc\w*|mismatch|delay\w*|postpone\w*|kindly (check|advise|share)|please (check|advise|share|clarify)|"
                      r"price|rate|incorrect|wrong|issue|problem)\b)", re.I)
DATE_RX = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](20\d{2}|\d{2})\b")
QUOTE_CUT = re.compile(r"(\n\s*(from:|sent:|-{2,}\s*original message|on .{4,80} wrote:|_{5,}|get outlook for)|\n>)", re.I)
AI_SYSTEM = ("You read a supplier's e-mail reply to a purchase order from Nishka Jewellery (UAE). Reply with ONE JSON object only: "
             '{"intent": "confirm" | "query" | "other", "delivery_date": "YYYY-MM-DD" or null, "summary": "one short sentence in English"}. '
             "confirm = the supplier accepts / confirms / acknowledges the order (possibly with a delivery date or a small note). "
             "query = they ask a question, raise a problem, cannot supply, or want a change of price, quantity, item or date. "
             "other = not about accepting the order (newsletter, invoice or statement only, auto-reply, thank-you without accepting).")
_lock = asyncio.Lock()
# pt.519 — a supplier replying "statement" gets the payment statement PDF by e-mail (own supplier address / company domain only)
STATEMENT_RX = re.compile(r"\bstatements?\b|\bsoa\b", re.I)
SENDING_RX = re.compile(r"\b(attached|attaching|enclosed|herewith|find\s+(the\s+)?(attached|enclosed|below)|our\s+(statement|soa)|statement\s+(is\s+)?(attached|enclosed|below))\b", re.I)
ASK_RX = re.compile(r"\b(send|share|resend|need|require|request|provide|kindly|please|pls|want|forward|copy)\b", re.I)
FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "ymail.com", "hotmail.com", "outlook.com", "live.com", "msn.com", "icloud.com", "me.com", "aol.com",
             "rediffmail.com", "proton.me", "protonmail.com", "gmx.com", "mail.com", "zoho.com"}
STATEMENT_COOLDOWN_H = 6
STATEMENT_MAX_POS = 5
PAYABLE = ("issued", "partially_received", "received", "closed")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def po_numbers(text: str) -> list:
    out = []
    for imp, y, n in PO_RX.findall(text or ""):
        num = f"PO-{'IMP-' if imp else ''}{y}-{int(n):04d}"
        if num not in out:
            out.append(num)
    return out


def new_part(text: str) -> str:
    """The supplier's own words: drop the quoted thread / signature tail a mail client appends."""
    t = (text or "").replace("\r", "")
    m = QUOTE_CUT.search(t)
    return re.sub(r"[ \t]+", " ", t[:m.start()] if m else t).strip()[:4000]


def _date_in(text: str) -> Optional[str]:
    today = (_now() + timedelta(hours=4)).date()
    for d, m, y in DATE_RX.findall(text or ""):
        try:
            v = datetime(int(y) + (2000 if len(y) == 2 else 0), int(m), int(d)).date()
        except ValueError:
            continue
        if v >= today:
            return v.isoformat()
    return None


def by_keywords(text: str) -> Optional[str]:
    c, q = bool(CONFIRM_RX.search(text or "")), bool(QUERY_RX.search(text or ""))
    if c and not q:
        return "confirm"
    if q and not c:
        return "query"
    return None


async def by_ai(po: dict, subject: str, text: str) -> dict:
    from emergentintegrations.llm.chat import UserMessage
    from helpers.ai_models import text_chat
    today = (_now() + timedelta(hours=4)).date().isoformat()
    chat = text_chat(f"po-reply-{uuid.uuid4()}", AI_SYSTEM)
    raw = await chat.send_message(UserMessage(text=f"Purchase order {po.get('number')} · expected delivery {po.get('expected_delivery') or 'not set'} · today {today}.\n"
                                                    f"Subject: {subject}\n\nSupplier wrote:\n{text[:3500]}"))
    m = re.search(r"\{.*\}", str(raw or ""), re.S)
    data = json.loads(m.group(0)) if m else {}
    intent = str(data.get("intent") or "other").lower()
    dd = str(data.get("delivery_date") or "")[:10]
    return {"intent": intent if intent in ("confirm", "query", "other") else "other", "delivery_date": dd if re.fullmatch(r"\d{4}-\d{2}-\d{2}", dd) and dd >= today else None,
            "summary": str(data.get("summary") or "")[:300]}


async def classify(po: dict, subject: str, text: str) -> dict:
    """{intent, delivery_date, summary, how} — the PO number picks the PO, the AI reads every reply; keywords only if the AI is down."""
    if not text.strip():
        return {"intent": "other", "delivery_date": None, "summary": "", "how": "empty"}
    try:
        r = await by_ai(po, subject, text)
        return {**r, "summary": r["summary"] or text[:300], "how": "ai"}
    except Exception as e:  # noqa: BLE001 — AI down: clear keywords decide, anything else goes to a person as a query
        logger.warning("[po-inbox] AI reader failed: %s", e)
        kw = by_keywords(text) or "query"
        return {"intent": kw, "delivery_date": _date_in(text) if kw == "confirm" else None, "summary": text[:300], "how": "keywords"}


def wants_statement(text: str) -> bool:
    """The first lines of the supplier's own words ask for a statement ("statement", "pls send SOA", "kindly share the statement")."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()][:2]
    return any(STATEMENT_RX.search(ln) and not SENDING_RX.search(ln) and (len(ln) <= 60 or ASK_RX.search(ln)) for ln in lines)


def sender_matches(sender: str, addresses: list) -> bool:
    """Exact address on record, or the same company domain (never a free-mail domain like gmail.com)."""
    sender = (sender or "").strip().lower()
    dom = sender.rsplit("@", 1)[-1]
    return sender in addresses or (dom not in FREE_MAIL and any(a.rsplit("@", 1)[-1] == dom for a in addresses))


async def _statement_for(po: dict, sender: str, name: str) -> dict:
    from routes.procurement import _hist, get_settings
    from routes.procurement_payments_board import deliver_statement, supplier_addresses
    base = {"number": po["number"], "po_id": po["po_id"], "to": sender}
    cutoff = (_now() - timedelta(hours=STATEMENT_COOLDOWN_H)).isoformat()
    if not sender_matches(sender, await supplier_addresses(po)):
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"], "history": {"$not": {"$elemMatch": {"action": "statement_refused", "at": {"$gt": cutoff}}}}}, {"$push": {"history": _hist({"employee_id": "supplier", "name": name}, "statement_refused",
                                                 f"{sender} asked for the payment statement — not sent: the address is not the supplier's on record")}})
        return {"status": "statement_refused", **base}
    if any(r.get("source") == "email_reply" and r.get("to") == sender and str(r.get("at") or "") > cutoff for r in po.get("payment_statements") or []):
        return {"status": "statement_recent", **base}
    rec = await deliver_statement(po, await get_settings(), {"employee_id": "system", "name": "Accounts"}, sender, None, source="email_reply")
    return {"status": "statement_sent", "email": rec["email"], **base}


async def handle_statement(nums: list, sender: str, name: str) -> dict:
    """Statement for the PO(s) named in the mail — else the sender's supplier's most recent POs that have payments."""
    from routes.procurement_payments_board import supplier_addresses
    if nums:
        pos = await db.proc_purchase_orders.find({"number": {"$in": nums}, "status": {"$in": list(PAYABLE)}}, {"_id": 0, "history": 0}).to_list(STATEMENT_MAX_POS)
    else:
        paid_po = await db.proc_payment_requests.distinct("po_id", {"status": "paid"})
        cands = await db.proc_purchase_orders.find({"po_id": {"$in": paid_po}, "status": {"$in": list(PAYABLE)}}, {"_id": 0, "history": 0}).sort("issued_at", -1).to_list(500)
        pos = [p for p in cands if sender_matches(sender, await supplier_addresses(p))][:STATEMENT_MAX_POS]
    if not pos:
        return {"status": "statement_none", "numbers": nums, "to": sender}
    rows = [await _statement_for(p, sender, name) for p in pos]
    return {"status": "statement_sent" if any(r["status"] == "statement_sent" for r in rows) else rows[0]["status"], "statements": rows}


BOUNCE_SUBJ = re.compile(r"^\s*(undeliverable|undelivered|not delivered|delivery (status notification \(failure\)|has failed|failure|failed)|mail delivery (failed|failure|subsystem)"
                         r"|returned mail|failure notice|non[- ]?delivery|message (not delivered|delivery failed|could not be delivered))", re.I)
BOUNCE_SENDER = re.compile(r"(postmaster|mailer-daemon|microsoftexchange|mail delivery)", re.I)
BOUNCE_REASON = re.compile(r"[^\n]*(couldn'?t be delivered|could not be delivered|wasn'?t found|does not exist|doesn'?t exist|address rejected|user unknown|no such user"
                           r"|mailbox (is )?(unavailable|full|not found)|recipient (address )?rejected|\b5\.\d\.\d+\b)[^\n]*", re.I)
ADDR_RX = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")


def is_bounce(subject: str, sender: str, text: str) -> bool:
    """pt.598 — a delivery-failure report (not a 'delayed' notice) from the mail server."""
    if re.search(r"delay", subject or "", re.I):
        return False
    return bool(BOUNCE_SUBJ.search(subject or "")) or (bool(BOUNCE_SENDER.search(sender or "")) and bool(BOUNCE_REASON.search((text or "")[:4000])))


async def handle_bounce(nums: list, text: str, received) -> dict:
    """pt.598 — the supplier e-mail of a PO bounced: pinned on the PO (fix the e-mail → send again) and the PO people are told."""
    from routes.procurement import _hist
    from routes.procurement_po_docs import BILL_SENDER, flag_email_problem, split_emails
    po = await db.proc_purchase_orders.find_one({"number": {"$in": nums}}, {"_id": 0, "history": 0})
    if not po:
        return {"status": "unknown_po", "numbers": nums}
    mails = po.get("supplier_emails") or []
    last = [a.lower() for a in ((mails[-1].get("to_list") or split_emails(mails[-1].get("to"))) if mails else [])]
    ever = {a.lower() for m in mails for a in (m.get("to_list") or split_emails(m.get("to")))}
    found = [a for a in ADDR_RX.findall(text or "") if a.lower() in ever]
    m = BOUNCE_REASON.search(text or "")
    reason = re.sub(r"\s+", " ", m.group(0) if m else (text or "")[:200]).strip()[:240] or "the mail server could not deliver it"
    to = found[0] if found else (mails[-1].get("to") if mails else "")
    if found and found[0].lower() not in last:   # an older address — the latest send went elsewhere
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(BILL_SENDER, "email_failed", f"An older e-mail to {to} bounced: {reason}")}})
        return {"status": "bounce_noted", "number": po["number"], "to": to}
    await flag_email_problem(po, "bounced", to, reason, at=_iso(received))
    return {"status": "bounced", "number": po["number"], "po_id": po["po_id"], "to": to, "reason": reason}


async def handle_mail(mail: dict, own_domain: str = "") -> dict:
    """mail = {subject, sender, sender_name, text, received}. Records the reply on the PO it names (pt.582 — at the time the mail arrived;
    a mail older than the PO's latest confirmation / query is only noted, never overrides it)."""
    from routes.procurement_po_docs import apply_supplier_ack
    from routes.travel_hotel_inbox import SKIP_RX, SKIP_SENDER
    subject, sender = mail.get("subject") or "", (mail.get("sender") or "").lower()
    if is_bounce(subject, sender, mail.get("text") or ""):   # pt.598 — before the skip: a bounce names the PO in the returned subject
        nums = po_numbers(subject) or po_numbers(mail.get("text") or "")
        return await handle_bounce(nums, mail.get("text") or "", mail.get("received")) if nums else {"status": "skipped", "reason": "bounce without a PO number"}
    if SKIP_RX.search(subject.strip()) or SKIP_SENDER.search(sender) or (own_domain and sender.endswith("@" + own_domain)):
        return {"status": "skipped", "reason": "auto-reply / bounce / company mail"}
    text = new_part(mail.get("text") or "")
    nums = po_numbers(subject) or po_numbers(text)
    name = (mail.get("sender_name") or sender.split("@")[0] or "Supplier")[:80]
    st = await handle_statement(nums, sender, name) if wants_statement(text) and _fresh(mail.get("received")) else None
    if not nums:
        return st or {"status": "ignored"}
    po = await db.proc_purchase_orders.find_one({"number": {"$in": nums}}, {"_id": 0, "history": 0})
    if not po:
        return st or {"status": "unknown_po", "numbers": nums}
    if po.get("status") not in OPEN:
        return st or {"status": "closed_po", "number": po.get("number"), "po_status": po.get("status")}
    c = await classify(po, subject, text)
    base = {"number": po["number"], "po_id": po["po_id"], "intent": c["intent"], "how": c["how"], "delivery_date": c["delivery_date"], "summary": c["summary"][:200]}
    if st:  # the statement request is already on the PO; a confirmation / query in the same mail is still recorded
        if c["intent"] == "other":
            return st
        base["statement"] = st
    if c["intent"] == "other" or _older_than_ack(po, mail.get("received")):
        from routes.procurement import _hist
        why = "not a confirmation or query" if c["intent"] == "other" else "older than the confirmation already on the PO"
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist({"employee_id": "supplier", "name": name}, "supplier_email", f"E-mail from {sender} ({why}): {c['summary'][:200]}")}})
        return {"status": "noted", **base}
    note = c["summary"] if c["intent"] == "query" or c["how"] == "ai" else ""
    await apply_supplier_ack(po, c["intent"], name, c["delivery_date"] or (str(po.get("expected_delivery") or "")[:10] or None), note[:500], source="email", to=sender,
                             at=_iso(mail.get("received")))
    return {"status": "recorded", **base}


def _iso(v) -> Optional[str]:
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(timezone.utc).isoformat() if v else None
    except ValueError:
        return None


def _older_than_ack(po: dict, received) -> bool:
    at, got = _iso((po.get("supplier_ack") or {}).get("at")), _iso(received)
    return bool(at and got and got < at)


def _fresh(received) -> bool:
    """A statement is only sent back for a request from the last few hours (the first pass reads a week of mail)."""
    got = _iso(received)
    return not got or got >= (_now() - timedelta(hours=STATEMENT_COOLDOWN_H)).isoformat()


async def poll_once(manual: bool = False) -> dict:
    """One pass over the Nishka One inbox since the cursor; safe on two pods (each message is claimed once)."""
    from routes import procurement_subscription_mail as sub_mail   # pt.646 — a seller's invoice forwarded by staff joins the subscription's bill
    from routes.travel_hotel_inbox import _attachments, _get, _mailbox, configured
    if not configured():
        return {"configured": False}
    if _lock.locked():
        return {"busy": True}
    async with _lock:
        mb = await _mailbox()
        own = mb.split("@")[-1].lower() if "@" in mb else ""
        st = await db[STATE].find_one({"key": "po_replies"}, {"_id": 0}) or {}
        since = st.get("cursor") or (_now() - timedelta(days=FIRST_LOOKBACK_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        out = {"checked": 0, "recorded": 0, "ignored": 0, "errors": 0, "since": since}
        newest = since
        await db[SEEN].create_index("msg_id", unique=True)
        try:
            sub_ctx = await sub_mail.context()
            async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=10.0)) as client:
                url, params, pages = f"/users/{mb}/mailFolders/inbox/messages", {
                    "$filter": f"receivedDateTime gt {since}", "$orderby": "receivedDateTime asc", "$top": "50",
                    "$select": "id,receivedDateTime,subject,from,uniqueBody,body,hasAttachments"}, 0
                while url and pages < 6:
                    page = await _get(client, url, params=params, headers={"Prefer": 'IdType="ImmutableId", outlook.body-content-type="text"'})
                    params, pages = None, pages + 1
                    for m in page.get("value") or []:
                        out["checked"] += 1
                        newest = max(newest, m.get("receivedDateTime") or newest)
                        frm = (m.get("from") or {}).get("emailAddress") or {}
                        subject = m.get("subject") or ""
                        body = ((m.get("uniqueBody") or {}).get("content") or (m.get("body") or {}).get("content") or "")
                        whole = (m.get("body") or {}).get("content") or body   # a forward keeps the seller's own mail in the quoted part
                        is_po = bool(po_numbers(subject) or po_numbers(body[:6000]) or wants_statement(new_part(body)))
                        is_sub = sub_mail.maybe(sub_ctx, frm.get("address") or "", subject, whole, bool(m.get("hasAttachments")))
                        if not (is_po or is_sub):
                            out["ignored"] += 1
                            continue
                        try:
                            await db[SEEN].insert_one({"msg_id": m["id"], "at": _now().isoformat(), "received": m.get("receivedDateTime"), "subject": subject[:200], "sender": (frm.get("address") or "")[:160]})
                        except DuplicateKeyError:
                            continue
                        try:
                            r = None
                            if is_sub:
                                r = await sub_mail.handle_invoice_mail({"subject": subject, "sender": frm.get("address") or "", "sender_name": frm.get("name") or "", "text": whole[:20000],
                                                                        "has_attachments": bool(m.get("hasAttachments"))}, lambda mid=m["id"]: _attachments(client, mb, mid))
                            if r is None:   # not a subscription invoice → the purchase-order reply handling
                                r = await handle_mail({"subject": subject, "sender": frm.get("address") or "", "sender_name": frm.get("name") or "", "text": body[:20000],
                                                       "received": m.get("receivedDateTime")}, own) if is_po else {"status": "ignored"}
                        except Exception as e:  # noqa: BLE001
                            logger.error("[po-inbox] message %s failed: %s", m.get("id", "")[-12:], e)
                            r = {"status": "error", "error": str(e)[:200]}
                            out["errors"] += 1
                        if r.get("status") != "error":
                            out["recorded" if r.get("status") in ("recorded", "statement_sent", "bounced", "sub_invoice_attached", "sub_invoice_kept", "sub_invoice_raised") else "ignored"] += 1
                        await db[SEEN].update_one({"msg_id": m["id"]}, {"$set": {"result": r}})
                    url = page.get("@odata.nextLink")
            await db[STATE].update_one({"key": "po_replies"}, {"$set": {"cursor": newest, "last_run": _now().isoformat(), "last_ok": _now().isoformat(), "last_error": None, "mailbox": mb,
                                                                        "last_result": out, "manual": manual}}, upsert=True)
        except Exception as e:  # noqa: BLE001 — cursor not advanced; the next pass retries
            logger.error("[po-inbox] poll failed: %s", e)
            await db[STATE].update_one({"key": "po_replies"}, {"$set": {"last_run": _now().isoformat(), "last_error": str(e)[:300], "mailbox": mb}}, upsert=True)
            out["error"] = str(e)[:300]
        return out


async def _loop():
    from routes.email_service import _is_preview_pod
    from routes.travel_hotel_inbox import configured
    await asyncio.sleep(90)
    logger.info("[po-inbox] poller started (every %ss, configured=%s)", POLL_SEC, configured())
    while True:
        try:
            if configured() and not _is_preview_pod():
                res = await poll_once()
                if res.get("recorded") or res.get("error"):
                    logger.info("[po-inbox] %s", res)
        except Exception as e:  # noqa: BLE001
            logger.error("[po-inbox] loop error: %s", e)
        await asyncio.sleep(POLL_SEC)


def start_po_reply_poller():
    asyncio.ensure_future(_loop())


async def _gate(request: Request) -> dict:
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    if not (caps["procurement"] or caps["admin"] or caps["coo"]):
        raise HTTPException(status_code=403, detail="Procurement, Vibin, 007 or admins only")
    return actor


@router.get("/supplier-inbox")
async def supplier_inbox_status(request: Request):
    from routes.email_service import _is_preview_pod
    from routes.travel_hotel_inbox import _mailbox, configured
    await _gate(request)
    st = await db[STATE].find_one({"key": "po_replies"}, {"_id": 0}) or {}
    recent = await db[SEEN].find({}, {"_id": 0, "msg_id": 0}).sort("at", -1).to_list(15)
    return {"configured": configured(), "mailbox": await _mailbox(), "auto": configured() and not _is_preview_pod(), "every_min": POLL_SEC // 60,
            "last_run": st.get("last_run"), "last_ok": st.get("last_ok"), "last_error": st.get("last_error"), "last_result": st.get("last_result"), "recent": recent}


@router.post("/supplier-inbox/check")
async def supplier_inbox_check(request: Request):
    from routes.travel_hotel_inbox import configured
    await _gate(request)
    if not configured():
        raise HTTPException(status_code=400, detail="The Nishka One mailbox is not connected yet — IT adds the 3 Microsoft codes first")
    return await poll_once(manual=True)


class ClassifyIn(BaseModel):
    text: str
    subject: Optional[str] = ""
    number: Optional[str] = ""


@router.post("/supplier-inbox/classify")
async def supplier_inbox_classify(body: ClassifyIn, request: Request):
    """Dry run of the reader on a pasted reply — nothing is recorded."""
    await _gate(request)
    text = new_part(body.text)
    return {"text_read": text, "po_numbers": po_numbers(f"{body.subject}\n{body.text}"), "statement_request": wants_statement(text), **await classify({"number": body.number or "PO", "expected_delivery": None}, body.subject or "", text)}
