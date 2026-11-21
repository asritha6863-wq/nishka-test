"""pt.567 — Accounts payment board · payment due dates on POs · Monday 'nobody asked for payment' summary.
(1) GET /payments/waiting — every payment asked (waiting for the Finance head) or approved (waiting for Accounts to pay), oldest first, with the
    working days each has waited (Mon–Sat), plus issued POs where nobody has asked yet.
(2) PUT /purchase-orders/{id}/payment-due — the requester / PO team sets when the supplier must be paid; the requester is reminded to ask Accounts
    1 week before, 3 working days before and on the due date (each once; only the latest one if the date is set late; drafts wait until issued).
(3) Monday 10:00 UAE (once per ISO week) → Settings unasked_digest_ids (Tharique, Javeed, Bimal): issued POs where nobody has asked for payment."""
import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers import proc_fx as fx
from routes import procurement_alerts as alerts
from routes import procurement_payreq as payreq

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-paydue"])
UNASKED_PO = (*payreq.NUDGE_PO, "billed")
DUE_STAGES = (("week", "in 1 week"), ("wd3", "in 3 working days"), ("due", "today"))
AMBER_WD, RED_WD = 3, 5
SUMMARY_HOUR = 10


def _r2(v) -> float:
    return round(float(v or 0) + 1e-9, 2)


def _today_uae(now=None) -> date:
    return payreq._uae(now or datetime.now(timezone.utc)).date()


def _ddmm(d) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def _date(s) -> Optional[date]:
    try:
        return date.fromisoformat(str(s or "")[:10])
    except ValueError:
        return None


def _level(wd: int) -> str:
    return "red" if wd >= RED_WD else "amber" if wd >= AMBER_WD else "ok"


def minus_working_days(d: date, n: int) -> date:
    while n:
        d -= timedelta(days=1)
        n -= d.weekday() != 6
    return d


def due_triggers(due: date) -> list:
    return [("week", due - timedelta(days=7)), ("wd3", minus_working_days(due, 3)), ("due", due)]


def _aed(amount, po: dict) -> float:
    return fx.to_aed(amount, po.get("currency"), po.get("fx_per_aed"))


async def unasked_pos() -> list:
    """Issued POs (and bill POs) where nobody has asked for any payment yet — QA POs left out."""
    out = []
    async for po in db.proc_purchase_orders.find({"status": {"$in": list(UNASKED_PO)}}, {"_id": 0, "history": 0}).sort("issued_at", 1):
        if _r2(po.get("total")) <= 0 or await payreq._is_test(po):
            continue
        if await db[payreq.COLL].count_documents({"po_id": po["po_id"], "status": {"$in": ["requested", "approved", "paid"]}}):
            continue
        if po.get("is_bill") and await db.proc_invoices.count_documents({"po_id": po["po_id"], "status": "paid"}):
            continue
        out.append(po)
    return out


def _po_row(po: dict, now) -> dict:
    since = po.get("issued_at") or po.get("created_at")
    due = _date(po.get("payment_due_date"))
    return {"po_id": po["po_id"], "pr_id": po.get("pr_id"), "number": po["number"], "supplier": (po.get("supplier") or {}).get("name") or "—", "branch": po.get("branch") or "", "status": po["status"],
            "is_bill": bool(po.get("is_bill")), "total": _r2(po.get("total")), "currency": fx.norm(po.get("currency")), "total_aed": _aed(po.get("total"), po),
            "requested_by": po.get("requested_by") or {}, "issued_at": since, "issued_wd": payreq.working_days_since(since, now) if since else 0,
            "payment_due_date": po.get("payment_due_date"), "due_in_days": (due - _today_uae(now)).days if due else None, "payment_terms": po.get("payment_terms") or ""}


# ───────────────────────── (1) payment board ─────────────────────────
@router.get("/payments/waiting")
async def payments_waiting(request: Request):
    from routes.procurement import _ctx, pay_scope
    from routes.procurement_pages import page_ok
    actor, settings, caps = await _ctx(request)
    if not await page_ok(actor, caps, settings, "/payment-board"):
        raise HTTPException(status_code=403, detail="The payment board is for Accounts, the Finance head, procurement and admins")
    ps = await pay_scope(actor, caps)
    now = datetime.now(timezone.utc)
    pos = {}
    rows = []
    q = {"status": {"$in": list(payreq.OPEN)}, **({"po_id": {"$in": ps["po_ids"]}} if ps is not None else {})}
    async for r in db[payreq.COLL].find(q, {"_id": 0, "history": 0, "asked": 0, "notified": 0}):
        po = pos.get(r["po_id"]) or await db.proc_purchase_orders.find_one({"po_id": r["po_id"]}, {"_id": 0, "history": 0}) or {}
        pos[r["po_id"]] = po
        since = r.get("requested_at") if r["status"] == "requested" else (r.get("approved_at") or r.get("requested_at"))
        wd = payreq.working_days_since(since, now) if since else 0
        rows.append({**r, "waiting_since": since, "waiting_wd": wd, "asked_wd": payreq.working_days_since(r["requested_at"], now) if r.get("requested_at") else wd,
                     "level": _level(wd), "amount_aed": _aed(r["amount"], po or r), "payment_due_date": po.get("payment_due_date"),
                     "accounts_told": [x.get("name") for x in r.get("accounts_told") or []]})
    rows.sort(key=lambda x: (-x["waiting_wd"], x.get("waiting_since") or ""))
    proof = []   # pt.568 — marked paid with one tap; the reference + slip still to add (the payment advice waits)
    async for r in db[payreq.COLL].find({"status": "paid", "proof_pending": True, **({"po_id": {"$in": ps["po_ids"]}} if ps is not None else {})}, {"_id": 0, "history": 0, "asked": 0, "notified": 0}).sort("paid_at", 1):
        po = pos.get(r["po_id"]) or await db.proc_purchase_orders.find_one({"po_id": r["po_id"]}, {"_id": 0, "history": 0}) or {}
        wd = payreq.working_days_since(r.get("paid_at"), now) if r.get("paid_at") else 0
        proof.append({**r, "waiting_wd": wd, "level": _level(wd), "amount_aed": _aed(r["amount"], po or r)})
    unasked = [_po_row(p, now) for p in await unasked_pos() if ps is None or p["po_id"] in ps["po_ids"]]
    unasked.sort(key=lambda x: (x["due_in_days"] if x["due_in_days"] is not None else 9999, -x["issued_wd"]))

    def _tot(rs, key="amount_aed"):
        return {"count": len(rs), "aed": _r2(sum(x[key] for x in rs))}
    to_approve, to_pay = [x for x in rows if x["status"] == "requested"], [x for x in rows if x["status"] == "approved"]
    return {"to_pay": to_pay, "to_approve": to_approve, "unasked": unasked, "proof_pending": proof, "can_pay": payreq.can_pay(actor, caps, settings),
            "totals": {"to_pay": _tot(to_pay), "to_approve": _tot(to_approve), "unasked": _tot(unasked, "total_aed"), "proof_pending": _tot(proof),
                       "oldest_wd": max([x["waiting_wd"] for x in rows] or [0])},
            "approver_names": await payreq._names(payreq.approver_ids(settings)), "payer_names": await payreq._names(payreq.payer_ids(settings)),
            "amber_wd": AMBER_WD, "red_wd": RED_WD}


# ───────────────────────── (2) payment due date ─────────────────────────
class DueIn(BaseModel):
    due_date: Optional[str] = None   # YYYY-MM-DD · empty = remove


def due_state(po: dict, now=None) -> Optional[dict]:
    due = _date(po.get("payment_due_date"))
    if not due:
        return None
    sent = po.get("pay_due_reminders") or {}
    return {"date": due.isoformat(), "in_days": (due - _today_uae(now)).days,
            "stages": [{"key": k, "label": lbl, "on": t.isoformat(), "sent_at": (sent.get(k) or {}).get("at"), "skipped": bool((sent.get(k) or {}).get("skipped"))}
                       for (k, t), (_k, lbl) in zip(due_triggers(due), DUE_STAGES)]}


async def can_set_due(po: dict, actor: dict, caps: dict, settings: dict) -> bool:
    from routes.procurement import can_manage_po
    if po.get("status") in ("cancelled", "closed"):
        return False
    return bool(caps["procurement"] or caps["admin"] or payreq.can_pay(actor, caps, settings) or await can_manage_po(po, actor, caps))


@router.put("/purchase-orders/{po_id}/payment-due")
async def set_payment_due(po_id: str, body: DueIn, request: Request):
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now, get_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not await can_set_due(po, actor, caps, settings):
        raise HTTPException(status_code=403, detail="Only the person who raised this PO, procurement, Accounts or an admin can set the payment due date")
    raw = (body.due_date or "").strip()
    due = _date(raw) if raw else None
    if raw and not due:
        raise HTTPException(status_code=400, detail="Give the due date as YYYY-MM-DD")
    if due and not (date(2020, 1, 1) <= due <= _today_uae() + timedelta(days=730)):
        raise HTTPException(status_code=400, detail="The due date must be within the next two years")
    old = po.get("payment_due_date")
    if (due.isoformat() if due else None) == old:
        return await get_po(po_id, request)
    note = f"Payment due {_ddmm(due)}" + (f" (was {_ddmm(_date(old))})" if old else "") if due else f"Payment due date removed (was {_ddmm(_date(old))})"
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": {"payment_due_date": due.isoformat() if due else None, "pay_due_reminders": {}, "updated_at": _now()},
                                                                "$push": {"history": _hist(actor, "payment_due_set", note)}})
    await _audit(actor, "payment_due_set", "purchase_order", po_id, po["number"], note, po.get("branch") or "")
    return await get_po(po_id, request)


def _due_text(po: dict, stage: str, due: date, today: date, settings_names: tuple, pay: dict) -> tuple:
    approver, payer = settings_names
    when = {"week": "in 1 week", "wd3": "in 3 working days", "due": "today" if due >= today else f"— it was due on {_ddmm(due)}"}[stage]
    total = alerts._money(po.get("total"), po.get("currency"))
    head = f"⏰ Payment due {_ddmm(due)} · {po['number']} · {(po.get('supplier') or {}).get('name')}"
    lead = (f"The payment for {po['number']} to {(po.get('supplier') or {}).get('name')} ({total}) is due {when}" + (f" (due {_ddmm(due)})" if stage != "due" else "")
            + (f", and {alerts._money(pay['remaining'], po.get('currency'))} of it is not asked for yet." if pay["requested"] or pay["paid"] else ", and nobody has asked Accounts for it yet.") +
            f" Open the PO and press “Ask for payment” — {payer} and the Accounts team are told at once, {approver} approves, then {payer} pays.")
    return head, lead


async def run_due_reminders(force: bool = False, dry_run: bool = False, now=None, po_ids: Optional[list] = None) -> dict:
    """Hourly (live): requester reminders 1 week / 3 working days / on the due date while part of the PO is still not asked for."""
    from routes.procurement import _hist, _now, get_settings
    now = now or datetime.now(timezone.utc)
    if not force and not payreq.in_remind_window(now):
        return {"skipped": "outside 10:00–19:00 UAE / Sunday", "sent": 0}
    settings, today, out = await get_settings(), _today_uae(now), []
    names = (", ".join(await payreq._names(payreq.approver_ids(settings))) or "the Finance head", ", ".join(await payreq._names(payreq.payer_ids(settings))) or "Accounts")
    q = {"payment_due_date": {"$nin": [None, ""]}, "status": {"$in": list(payreq.PAYABLE_PO)}, **({"po_id": {"$in": list(po_ids)}} if po_ids else {})}
    async for po in db.proc_purchase_orders.find(q, {"_id": 0, "history": 0}):
        due = _date(po.get("payment_due_date"))
        sent = po.get("pay_due_reminders") or {}
        hit = [k for k, t in due_triggers(due) if t <= today] if due else []
        pay = await payreq.for_po(po) if hit and hit[-1] not in sent else None
        if not pay or pay["remaining"] <= 0:
            continue
        stage = hit[-1]
        pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "ticket_number": 1}) or {}
        eid = payreq.nudge_target(po, pr)
        row = {"po_id": po["po_id"], "number": po["number"], "stage": stage, "to": eid, "due": due.isoformat()}
        if dry_run:
            out.append(row)
            continue
        people = await payreq._people([eid], po) if eid else []
        sets = {f"pay_due_reminders.{k}": {"at": _now(), "skipped": True} for k in hit[:-1] if k not in sent}
        if people:
            head, lead = _due_text(po, stage, due, today, names, pay)
            link = payreq._pay_link(po["po_id"])
            res = await alerts._dispatch(kind="po_pay_due", pr=payreq._pr_of(po), people=people, wa_text=f"{head} | {lead} | {link}", subject=f"[Nishka One] {head}",
                                         html=alerts._html(head.replace("⏰ ", ""), lead, [("Purchase order", po["number"]), ("Supplier", (po.get("supplier") or {}).get("name")),
                                                                                         ("PO total", alerts._money(po.get("total"), po.get("currency"))), ("Payment due", _ddmm(due)),
                                                                                         ("Payment terms", po.get("payment_terms") or "—")], "Ask for payment", link, "#B45309"),
                                         settings=settings, notif_title=head[:80], notif_type="procurement", po=po, notif_message=lead)
            r = res[0] if res else {}
            row.update(whatsapp=r.get("whatsapp"), email=r.get("email"))
        else:
            row["status"] = "no requester to tell"
        sets[f"pay_due_reminders.{stage}"] = {"at": _now(), **{k: row.get(k) for k in ("whatsapp", "email", "status") if row.get(k)}}
        label = dict(DUE_STAGES)[stage]
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": sets, "$push": {"history": _hist(
            alerts.SYSTEM, "pay_due_reminder", f"Payment due {_ddmm(due)} ({label}) — {alerts._first((people[0] if people else {}).get('name') or '') or 'nobody'} reminded to ask Accounts · WhatsApp {row.get('whatsapp') or '—'} · e-mail {row.get('email') or '—'}")}})
        out.append(row)
    return {"sent": len([x for x in out if not dry_run]), "dry_run": dry_run, "results": out}


MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def _date_in_terms(terms: str) -> Optional[date]:
    m = re.search(r"\b(\d{1,2})[-/. ]([A-Za-z]{3,9}|\d{1,2})[-/. ,]+(\d{4})\b", terms or "")
    if not m:
        return None
    mon = MONTHS.get(m.group(2)[:3].lower()) if m.group(2).isalpha() else int(m.group(2))
    try:
        return date(int(m.group(3)), int(mon or 0), int(m.group(1)))
    except (TypeError, ValueError):
        return None


def suggest_due(po: dict, now=None) -> str:
    """pt.568 — pre-fill for the issue box: a date written in the terms · 'advance' → today · 'N days' → today + N."""
    from routes.procurement import _credit_days
    terms = str(po.get("payment_terms") or "")
    named = _date_in_terms(terms)
    if named:
        return named.isoformat()
    days = po.get("credit_days") if po.get("credit_days") is not None else _credit_days(terms)
    return (_today_uae(now) + timedelta(days=int(days or 0))).isoformat()


def issue_due(po: dict, raw: Optional[str], skip: bool) -> tuple:
    """($set fields, history note) for issuing — a due date, or a deliberate 'No due date'; nothing → the issue is refused."""
    raw = (raw or "").strip()
    if raw:
        d = _date(raw)
        if not d:
            raise HTTPException(status_code=400, detail="Give the payment due date as YYYY-MM-DD")
        if not (date(2020, 1, 1) <= d <= _today_uae() + timedelta(days=730)):
            raise HTTPException(status_code=400, detail="The payment due date must be within the next two years")
        return {"payment_due_date": d.isoformat(), "pay_due_reminders": {}}, f"Payment due {_ddmm(d)} (set when issuing)"
    if po.get("payment_due_date"):
        return {}, ""
    if skip:
        return {"payment_due_skipped": True}, "Issued without a payment due date (the issuer ticked 'No due date')"
    raise HTTPException(status_code=400, detail="Set the payment due date — or tick “No due date” — before issuing the PO")


# ───────────────────────── (3) Monday summary ─────────────────────────
def summary_ids(settings: dict) -> list:
    return [str(x) for x in settings.get("unasked_digest_ids") or [] if str(x)]


def _summary_messages(rows: list, first: str) -> tuple:
    board = f"{alerts._base_url()}/api/portal?page=procurement&route=/payment-board"
    aed = _r2(sum(r["total_aed"] for r in rows))
    head = f"📋 Monday · {len(rows)} issued PO{'' if len(rows) == 1 else 's'} — nobody has asked for payment yet"
    lines = [f"• {r['number']} · {r['supplier']} · {alerts._money(r['total'], r['currency'])} · {alerts._first((r['requested_by'] or {}).get('name') or '') or '—'} · issued {r['issued_wd']} working day{'' if r['issued_wd'] == 1 else 's'} ago"
             + (f" · due {_ddmm(_date(r['payment_due_date']))}" if r.get("payment_due_date") else "") + (" · bill" if r["is_bill"] else "") for r in rows]
    wa = f"{head} (≈ {alerts._money(aed)})\n" + "\n".join(lines[:15]) + (f"\n…and {len(lines) - 15} more" if len(lines) > 15 else "") + f"\nPayment board: {board}"
    trs = [(f"{r['number']} · {r['supplier']}", f"{alerts._money(r['total'], r['currency'])} · {(r['requested_by'] or {}).get('name') or '—'} · issued {r['issued_wd']} wd ago"
            + (f" · due {_ddmm(_date(r['payment_due_date']))}" if r.get("payment_due_date") else "")) for r in rows]
    lead = (f"Hi {first}, these issued purchase orders have no payment request yet (≈ {alerts._money(aed)} in total). The requester asks from the PO page "
            f"(“Ask for payment”); the oldest are at the top.")
    return head, wa, alerts._html(head.replace("📋 ", ""), lead, trs, "Open the payment board", board, "#0F766E")


async def run_unasked_summary(force: bool = False, dry_run: bool = False, now=None) -> dict:
    """Monday from 10:00 UAE, once per ISO week (claimed in proc_flags before sending)."""
    from pymongo.errors import DuplicateKeyError
    from routes.procurement import get_settings
    now = now or datetime.now(timezone.utc)
    u = payreq._uae(now)
    week = f"unasked_summary:{u.isocalendar()[0]}-W{u.isocalendar()[1]:02d}"
    if not force and not dry_run:
        if u.weekday() != 0 or not (SUMMARY_HOUR <= u.hour < 19):
            return {"skipped": "not Monday 10:00–19:00 UAE"}
        if await db.proc_flags.find_one({"_id": week}):
            return {"skipped": "already sent this week"}
    settings = await get_settings()
    rows = [_po_row(p, now) for p in await unasked_pos()]
    people = await alerts._contacts({"employee_id": {"$in": summary_ids(settings)}}) if summary_ids(settings) else []
    if dry_run:
        return {"dry_run": True, "count": len(rows), "rows": rows, "to": [{"employee_id": p["employee_id"], "name": p["name"]} for p in people],
                "preview": _summary_messages(rows, "there")[1] if rows else ""}
    if not force:
        try:
            await db.proc_flags.insert_one({"_id": week, "at": now.isoformat()})
        except DuplicateKeyError:
            return {"skipped": "already sent this week"}
    if not rows or not people:
        return {"sent": 0, "count": len(rows), "skipped": "nothing unasked" if not rows else "nobody named"}
    sent = []
    for p in people:
        head, wa, html = _summary_messages(rows, alerts._first(p.get("name")))
        sent += await alerts._dispatch(kind="unasked_summary", pr={"pr_id": None, "number": week, "branch": ""}, people=[p], wa_text=wa, subject=f"[Nishka One] {head}", html=html,
                                       settings=settings, notif_title=head[:80], notif_type="procurement", ref=("procurement", "payment-board"),
                                       notif_message=f"{len(rows)} issued PO(s) without a payment request — see the payment board.")
    if not force:
        await db.proc_flags.update_one({"_id": week}, {"$set": {"count": len(rows), "sent": sent}})
    return {"sent": len(sent), "count": len(rows), "recipients": sent}


# ───────────────────────── (4) daily list of late payments (owner: Javeed, while any is 5+ working days) ─────────────────────────
LATE_HOUR = 10   # owner: 10:00 UAE, Monday to Saturday


def late_ids(settings: dict) -> list:
    return [str(x) for x in settings.get("late_pay_ids") or [] if str(x)]


async def late_rows(now=None) -> tuple:
    now = now or datetime.now(timezone.utc)
    late, proof = [], []
    async for r in db[payreq.COLL].find({"status": {"$in": list(payreq.OPEN)}}, {"_id": 0, "history": 0, "asked": 0, "notified": 0}):
        po = await db.proc_purchase_orders.find_one({"po_id": r["po_id"]}, {"_id": 0, "created_by": 1, "number": 1})
        if po and await payreq._is_test(po):
            continue
        since = r.get("requested_at") if r["status"] == "requested" else (r.get("approved_at") or r.get("requested_at"))
        wd = payreq.working_days_since(since, now) if since else 0
        if wd >= RED_WD:
            late.append({**r, "waiting_wd": wd})
    async for r in db[payreq.COLL].find({"status": "paid", "proof_pending": True}, {"_id": 0, "number": 1, "po_number": 1, "supplier_name": 1, "amount": 1, "currency": 1, "paid_at": 1}):
        proof.append(r)
    late.sort(key=lambda x: -x["waiting_wd"])
    return late, proof


def _late_messages(late: list, proof: list, first: str, settings_names: tuple) -> tuple:
    approver, payer = settings_names
    board = f"{alerts._base_url()}/api/portal?page=procurement&route=/payment-board"
    head = f"⏳ {len(late)} supplier payment{'' if len(late) == 1 else 's'} waiting 5+ working days"
    who = lambda r: f"waiting for {approver}'s approval" if r["status"] == "requested" else f"approved — {payer} to pay"  # noqa: E731
    lines = [f"• {r['number']} · {r['supplier_name']} · {alerts._money(r['amount'], r.get('currency'))} · {r['waiting_wd']} wd · {who(r)} · {r['po_number']}" for r in late]
    tail = f"\n+ {len(proof)} marked paid without the reference / slip yet" if proof else ""
    wa = f"{head}\n" + "\n".join(lines[:15]) + (f"\n…and {len(lines) - 15} more" if len(lines) > 15 else "") + tail + f"\nPayment board: {board}"
    rows = [(f"{r['number']} · {r['supplier_name']}", f"{alerts._money(r['amount'], r.get('currency'))} · {r['waiting_wd']} working days · {who(r)} · {r['po_number']}") for r in late]
    rows += [(f"{r['number']} · {r['supplier_name']}", "marked paid — reference + slip still to add") for r in proof]
    lead = f"Hi {first}, these supplier payments have waited 5 or more working days at their step (oldest first). You get this list every working morning while any is late."
    return head, wa, alerts._html(head.replace("⏳ ", ""), lead, rows, "Open the payment board", board, "#B91C1C")


async def run_late_digest(force: bool = False, dry_run: bool = False, now=None) -> dict:
    """Every working morning from 10:00 UAE (Mon–Sat), once per day, while any payment waits 5+ working days."""
    from pymongo.errors import DuplicateKeyError
    from routes.procurement import get_settings
    now = now or datetime.now(timezone.utc)
    u = payreq._uae(now)
    key = f"late_payments:{u.date().isoformat()}"
    if not force and not dry_run:
        if u.weekday() == 6 or not (LATE_HOUR <= u.hour < 19):
            return {"skipped": "not a working morning"}
        if await db.proc_flags.find_one({"_id": key}):
            return {"skipped": "already sent today"}
    settings = await get_settings()
    late, proof = await late_rows(now)
    people = await alerts._contacts({"employee_id": {"$in": late_ids(settings)}}) if late_ids(settings) else []
    names = (", ".join(await payreq._names(payreq.approver_ids(settings))) or "the Finance head", ", ".join(await payreq._names(payreq.payer_ids(settings))) or "Accounts")
    if dry_run:
        return {"dry_run": True, "count": len(late), "rows": late, "proof_pending": len(proof), "to": [{"employee_id": p["employee_id"], "name": p["name"]} for p in people],
                "preview": _late_messages(late, proof, "there", names)[1] if late else ""}
    if not late or not people:
        return {"sent": 0, "count": len(late), "skipped": "nothing late" if not late else "nobody named"}
    if not force:
        try:
            await db.proc_flags.insert_one({"_id": key, "at": now.isoformat()})
        except DuplicateKeyError:
            return {"skipped": "already sent today"}
    sent = []
    for p in people:
        head, wa, html = _late_messages(late, proof, alerts._first(p.get("name")), names)
        sent += await alerts._dispatch(kind="late_payments", pr={"pr_id": None, "number": key, "branch": ""}, people=[p], wa_text=wa, subject=f"[Nishka One] {head}", html=html,
                                       settings=settings, notif_title=head[:80], notif_type="procurement", ref=("procurement", "payment-board"),
                                       notif_message=f"{len(late)} supplier payment(s) waiting 5+ working days — see the payment board.")
    if not force:
        await db.proc_flags.update_one({"_id": key}, {"$set": {"count": len(late), "sent": sent}})
    return {"sent": len(sent), "count": len(late), "recipients": sent}


class RunIn(BaseModel):
    dry_run: Optional[bool] = True


# ───────────────────────── (5) pt.569 — morning slip reminder (owner: 10:00 UAE, Mon–Sat, like the late list) ─────────────────────────
async def slip_rows() -> dict:
    """Paid in one tap, reference + slip still missing → grouped by the person who marked them paid (QA rows only to QA people)."""
    from routes.procurement import get_settings
    out, fallback = {}, None
    async for r in db[payreq.COLL].find({"status": "paid", "proof_pending": True}, {"_id": 0, "history": 0, "asked": 0, "notified": 0}).sort("paid_at", 1):
        eid = str((r.get("paid_by") or {}).get("employee_id") or "")
        if not eid:
            fallback = fallback if fallback is not None else payreq.payer_ids(await get_settings())
            eid = fallback[0] if fallback else ""
        po = await db.proc_purchase_orders.find_one({"po_id": r["po_id"]}, {"_id": 0, "created_by": 1, "number": 1})
        if not eid or (po and await payreq._is_test(po) and not await payreq._is_test({"created_by": {"employee_id": eid}})):
            continue
        out.setdefault(eid, []).append(r)
    return out


def _slip_messages(rows: list, first: str) -> tuple:
    board = f"{alerts._base_url()}/api/portal?page=procurement&route=/payment-board"
    head = f"📎 {len(rows)} payment{'' if len(rows) == 1 else 's'} marked paid — reference + slip still to add"
    lines = [f"• {r['number']} · {r['supplier_name']} · {alerts._money(r['amount'], r.get('currency'))} · paid {_ddmm(_date(r.get('paid_at')))} · {r['po_number']}" for r in rows]
    wa = f"{head}\n" + "\n".join(lines[:15]) + (f"\n…and {len(lines) - 15} more" if len(lines) > 15 else "") + \
        "\nThe buyer and the supplier get the payment advice only after you add them — phone: Procurement → Payment board → Add reference + slip." + f"\nPayment board: {board}"
    html_rows = [(f"{r['number']} · {r['supplier_name']}", f"{alerts._money(r['amount'], r.get('currency'))} · marked paid {_ddmm(_date(r.get('paid_at')))} · {r['po_number']}") for r in rows]
    lead = f"Hi {first}, you marked these supplier payments paid but the bank reference + payment slip are not added yet. The payment advice goes to the buyer and the supplier only once they are in. You get this every working morning until they are done."
    return head, wa, alerts._html(head.replace("📎 ", ""), lead, html_rows, "Open the payment board", board, "#B45309")


async def run_slip_reminder(force: bool = False, dry_run: bool = False, now=None) -> dict:
    """Every working morning from 10:00 UAE (Mon–Sat), once per day: whoever marked a payment paid without the reference + slip."""
    from pymongo.errors import DuplicateKeyError
    from routes.procurement import get_settings
    now = now or datetime.now(timezone.utc)
    u = payreq._uae(now)
    key = f"slip_reminder:{u.date().isoformat()}"
    if not force and not dry_run:
        if u.weekday() == 6 or not (LATE_HOUR <= u.hour < 19):
            return {"skipped": "not a working morning"}
        if await db.proc_flags.find_one({"_id": key}):
            return {"skipped": "already sent today"}
    groups = await slip_rows()
    people = {p["employee_id"]: p for p in await alerts._contacts({"employee_id": {"$in": list(groups)}})} if groups else {}
    if dry_run:
        return {"dry_run": True, "to": [{"employee_id": e, "name": (people.get(e) or {}).get("name"), "count": len(rs), "numbers": [r["number"] for r in rs]} for e, rs in groups.items()]}
    if not groups:
        return {"sent": 0, "skipped": "nothing waiting for a slip"}
    if not force:
        try:
            await db.proc_flags.insert_one({"_id": key, "at": now.isoformat()})
        except DuplicateKeyError:
            return {"skipped": "already sent today"}
    settings, sent = await get_settings(), []
    for eid, rs in groups.items():
        p = people.get(eid)
        if not p:
            continue
        head, wa, html = _slip_messages(rs, alerts._first(p.get("name")))
        sent += await alerts._dispatch(kind="slip_reminder", pr={"pr_id": None, "number": key, "branch": ""}, people=[p], wa_text=wa, subject=f"[Nishka One] {head}", html=html,
                                       settings=settings, notif_title=head[:80], notif_type="procurement", ref=("procurement", "payment-board"),
                                       notif_message=f"{len(rs)} payment(s) marked paid — add the bank reference + slip so the payment advice goes out.")
    if not force:
        await db.proc_flags.update_one({"_id": key}, {"$set": {"sent": sent}})
    return {"sent": len(sent), "recipients": sent}


@router.post("/payments/slip-reminder")
async def slip_reminder_now(body: RunIn, request: Request):
    """Admins: preview (default) or send the morning slip reminder now (does not count as today's automatic one)."""
    from routes.procurement import _ctx
    _a, _s, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_slip_reminder(force=True, dry_run=body.dry_run is not False)


@router.post("/payments/unasked-summary")
async def unasked_summary_now(body: RunIn, request: Request):
    """Admins: preview (default) or send the Monday summary now (does not count as this week's automatic one)."""
    from routes.procurement import _ctx
    _a, _s, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_unasked_summary(force=True, dry_run=body.dry_run is not False)


@router.post("/payments/late-digest")
async def late_digest_now(body: RunIn, request: Request):
    """Admins: preview (default) or send the daily late-payments list now."""
    from routes.procurement import _ctx
    _a, _s, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_late_digest(force=True, dry_run=body.dry_run is not False)


@router.post("/payments/due-reminders/run")
async def due_reminders_now(body: RunIn, request: Request):
    """Admins: which due-date reminders would go now (dry run by default)."""
    from routes.procurement import _ctx
    _a, _s, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_due_reminders(force=True, dry_run=body.dry_run is not False)
