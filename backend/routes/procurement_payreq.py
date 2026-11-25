"""pt.443 / pt.517 — Payment requests on a purchase order.
The buyer (whoever raised the PO, the category's PO owner, procurement) asks for an advance (e.g. 50 % once the PO is with the
supplier), the balance (only once the supplier's invoice for the PO is approved) or the full amount
→ the Finance head approves (Settings `pay_approver_ids`, default Tharique 107 — WhatsApp one-tap + e-mail with the PO PDF + bell)
→ Accounts pays (Settings `payer_ids`, default Bimal 081 — WhatsApp + e-mail with the PO PDF + proforma) and records the bank
reference (+ optional transfer slip) → the supplier (WhatsApp note, no links + e-mail with the slip) and the buyer are told.
When the PO is fully paid its approved supplier invoices are settled (bill cleared → the request closes). QA POs never reach real people."""
import html as _html
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from database import db
from helpers import object_storage
from routes import procurement_alerts as alerts

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-payments"])
COLL = "proc_payment_requests"
KIND = "payreq"  # approval-engine adapter (routes/approval_adapters.py)
KINDS = {"advance": "Advance", "balance": "Balance", "full": "Full payment"}
PAYABLE_PO = ("issued", "partially_received", "received", "closed", "billed")   # pt.560 — bill POs: the requester asks for the payment
OPEN = ("requested", "approved")
STATUS_TEXT = {"requested": "waiting for approval", "approved": "approved — waiting for payment", "paid": "paid", "rejected": "rejected", "cancelled": "withdrawn"}


RELEASE_DEFAULT = ["007", "107", "081"]   # pt.590 — owner: only 007, Tharique (Finance head) and Bimal (Accounts) open a payment before the supplier accepts


def release_ids(settings: Optional[dict]) -> list:
    return [str(x) for x in ((settings or {}).get("payment_release_ids") or RELEASE_DEFAULT)]


async def payment_lock(po: dict) -> Optional[str]:
    """pt.590 — no payment until the supplier accepts the PO or the goods / service are confirmed received. Bills never wait; a release by 007 · Tharique · Bimal opens it."""
    if po.get("is_bill") or po.get("payment_release") or (po.get("supplier_ack") or {}).get("status") == "confirmed":
        return None
    if po.get("status") in ("partially_received", "received", "closed") or any(float(ln.get("received_qty") or 0) > 0 for ln in po.get("lines") or []):
        return None
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "goods_received": 1}) if po.get("pr_id") else None
    if (pr or {}).get("goods_received"):
        return None
    return (f"{(po.get('supplier') or {}).get('name') or 'The supplier'} has not accepted {po.get('number')} yet. Payment opens once they accept it "
            "(the link in the PO e-mail, a recorded e-mail reply or WhatsApp) or the goods / service are confirmed received.")


async def lock_state(po: dict, actor: dict, settings: dict) -> dict:
    text = await payment_lock(po)
    ids = release_ids(settings)
    return {"locked": bool(text), "text": text, "released": po.get("payment_release"), "release_names": await _names(ids),
            "can_release": bool(text) and str(actor.get("employee_id") or "") in ids}


class ReleaseIn(BaseModel):
    reason: str = ""


class PayReqIn(BaseModel):
    kind: str = "advance"
    pct: Optional[float] = None
    amount: Optional[float] = None
    note: Optional[str] = ""
    file_id: Optional[str] = None  # proforma / supplier payment request uploaded via POST /attachments


class PaidIn(BaseModel):
    payment_ref: Optional[str] = ""
    paid_at: Optional[str] = None
    note: Optional[str] = ""
    file_id: Optional[str] = None  # pt.519 — payment slip (required), e-mailed to the buyer and the supplier
    later: Optional[bool] = False  # pt.568 — one tap 'Paid' now; the reference + slip follow (the payment advice waits for them)


class NoteIn(BaseModel):
    note: Optional[str] = ""


def _r2(v) -> float:
    return round(float(v or 0) + 1e-9, 2)


def _clean(r: dict) -> dict:
    r.pop("_id", None)
    return r


def _pct(rec: dict) -> str:
    return str(rec["pct"]).rstrip("0").rstrip(".") if rec.get("pct") else ""


def _kind_text(rec: dict) -> str:
    """'50% advance' · 'balance' · 'full payment' — for messages."""
    if rec["kind"] == "advance":
        return f"{_pct(rec)}% advance" if rec.get("pct") else "advance"
    return KINDS[rec["kind"]].lower()


def approver_ids(settings: dict) -> list:
    return [str(x) for x in (settings.get("pay_approver_ids") or settings.get("finance_ids") or [])]


def payer_ids(settings: dict) -> list:
    return [str(x) for x in (settings.get("payer_ids") or settings.get("finance_ids") or [])]


def can_approve(actor: dict, caps: dict, settings: dict) -> bool:
    return bool(caps["admin"] or str(actor.get("employee_id")) in approver_ids(settings))


def can_pay(actor: dict, caps: dict, settings: dict) -> bool:
    return bool(caps["admin"] or caps["finance"] or str(actor.get("employee_id")) in payer_ids(settings))


async def _names(ids: list) -> list:
    rows = {str(u["employee_id"]): u.get("name") or "" async for u in db.users.find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1})}
    return [alerts._first(rows.get(i) or i) for i in ids]


async def _is_test(po: dict) -> bool:
    from routes.procurement_po_approval import _is_test as po_is_test
    return await po_is_test(po)


async def _people(ids: list, po: dict) -> list:
    """Contacts for these ids — only QA accounts when the PO belongs to a QA account."""
    ids = [str(i) for i in ids if i and str(i) != "system"]
    people = await alerts._contacts({"employee_id": {"$in": ids}}) if ids else []
    if people and await _is_test(po):
        qa = {str(u["employee_id"]) async for u in db.users.find({"employee_id": {"$in": [p["employee_id"] for p in people]}, "is_test_account": True}, {"_id": 0, "employee_id": 1})}
        people = [p for p in people if p["employee_id"] in qa]
    return people


def _pr_of(po: dict) -> dict:
    return {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch")}


async def for_po(po: dict, settings: Optional[dict] = None) -> dict:
    """List + money summary used by GET /purchase-orders/{id} and the PO page card."""
    rows = [_clean(r) async for r in db[COLL].find({"po_id": po["po_id"]}).sort("requested_at", 1)]
    total = _r2(po.get("total"))
    requested = _r2(sum(r["amount"] for r in rows if r["status"] in OPEN))
    paid = _r2(sum(r["amount"] for r in rows if r["status"] == "paid"))
    inv = await db.proc_invoices.find_one({"po_id": po["po_id"], "status": {"$in": ["approved", "paid"]}}, {"_id": 0, "number": 1})
    out = {"rows": rows, "total": total, "requested": requested, "paid": paid, "remaining": _r2(max(0.0, total - requested - paid)), "balance_ready": bool(inv)}
    if settings is not None:
        out["approver_names"] = await _names(approver_ids(settings))
        out["payer_names"] = await _names(payer_ids(settings))
        out["accounts_names"] = await _names([i for i in await accounts_team_ids(settings) if i not in approver_ids(settings)])
    return out


async def accounts_team_ids(settings: dict) -> list:
    """pt.566 — told the moment a payment is asked: the payer(s) + Settings `pay_fyi_ids`, else everyone in the FINANCE & ACCOUNTS department."""
    named = [str(x) for x in settings.get("pay_fyi_ids") or [] if str(x)]
    if not named:
        named = [str(u["employee_id"]) async for u in db.users.find({**alerts._ACTIVE, "department": {"$regex": "FINANCE|ACCOUNT", "$options": "i"}, "is_test_account": {"$ne": True}},
                                                                     {"_id": 0, "employee_id": 1}).sort("employee_id", 1)]
    return list(dict.fromkeys(payer_ids(settings) + named))


# ───────────────────────── messages ─────────────────────────
def _rows(po: dict, rec: dict, who: str) -> list:
    return [("Payment request", rec["number"]), ("Type", KINDS[rec["kind"]] + (f" · {_pct(rec)}% of the PO" if rec.get("pct") else "")),
            ("Amount", f"{alerts._money(rec['amount'], rec.get('currency'))}"), ("Purchase order", f"{po['number']} · total {alerts._money(po.get('total'), po.get('currency'))}"),
            ("Supplier", po["supplier"]["name"]), ("Payment terms", po.get("payment_terms") or "—"), ("Store", po.get("branch", "")), ("Raised by", who), ("Note", rec.get("note") or "—")]


async def _attach(rec: dict, po: dict, settings: dict) -> list:
    from helpers.po_pdf import build_po_pdf
    from routes.procurement import po_pdf_context
    out = [(f"{po['number']}.pdf", build_po_pdf(await po_pdf_context(po, settings)), "application/pdf")]
    out += await _file_bytes(rec.get("file"))
    return out


async def _file_bytes(f: Optional[dict]) -> list:
    if not f:
        return []
    try:
        res = await run_in_threadpool(object_storage.get_object, f["storage_path"])
        if res:
            return [(f["name"], res[0], f.get("content_type") or res[1])]
    except Exception as e:  # noqa: BLE001
        logger.warning("[payreq] attachment skipped: %s", e)
    return []


async def _mail(people: list, subject: str, html: str, attachments: list) -> dict:
    from routes.email_service import send_email_with_attachments
    out = {}
    emails = [p["email"] for p in people if p.get("email")]
    if not emails:
        return out
    try:
        res = await send_email_with_attachments(emails, subject, html, attachments)
    except Exception as e:  # noqa: BLE001
        res = {"success": False, "error": str(e)}
    st = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else f"failed: {res.get('error') or 'unknown'}"
    return {p["employee_id"]: st for p in people if p.get("email")}


async def _ask_approver(po: dict, rec: dict, settings: dict) -> list:
    """Finance head: WhatsApp one-tap Approve / Reject (approval engine) + e-mail with the PO PDF / proforma and the buttons + bell."""
    from routes import approval_engine
    who = alerts._first((rec.get("requested_by") or {}).get("name") or "") or "Procurement"
    head = f"💳 Payment to approve · {rec['number']} · {po['supplier']['name']}"
    lead = (f"{who} asks to pay the {_kind_text(rec)} of {alerts._money(rec['amount'], rec.get('currency'))} to {po['supplier']['name']} for {po['number']} "
            f"(PO total {alerts._money(po.get('total'), po.get('currency'))}). Once you approve, Accounts ({', '.join(await _names(payer_ids(settings)))}) pays.")
    out = []
    for p in await _people(rec.get("approver_ids") or approver_ids(settings), po):
        row = await approval_engine.request(KIND, rec["req_id"], p["employee_id"], head=head, lead=lead, notif_type="proc_payment_approval", reference_type="purchase_order",
                                            reference_id=po["po_id"], whatsapp=bool(settings.get("notify_whatsapp", True)), email=False)
        if settings.get("notify_email", True) and p.get("email"):
            link = await approval_engine._link(KIND, rec["req_id"], "", p["employee_id"], "email")
            html = alerts._html(f"Payment to approve · {po['number']}", lead, _rows(po, rec, who), "Open the purchase order", alerts.po_link(po["po_id"])).replace(
                "</body>", f"<div style='max-width:560px;margin:0 auto 24px;padding:0 20px'>{approval_engine._buttons(link)}</div></body>")
            row["email"] = (await _mail([p], f"[Nishka One] Approve payment {rec['number']} — {po['number']} · {po['supplier']['name']} · {alerts._money(rec['amount'], rec.get('currency'))}",
                                        html, await _attach(rec, po, settings))).get(p["employee_id"])
        out.append(row)
    await db[COLL].update_one({"req_id": rec["req_id"]}, {"$set": {"asked": out}})
    return out


async def _ask_payer(po: dict, rec: dict, settings: dict) -> list:
    """Accounts: WhatsApp + e-mail (PO PDF + proforma) + bell — pay and record the bank reference."""
    who = alerts._first((rec.get("requested_by") or {}).get("name") or "") or "Procurement"
    ok_by = alerts._first((rec.get("approved_by") or {}).get("name") or "") or "The Finance head"
    people = await _people(payer_ids(settings), po)
    wa = (f"💳 {ok_by} has approved, please proceed with payment · {rec['number']} — {_kind_text(rec)} {alerts._money(rec['amount'], rec.get('currency'))} to {po['supplier']['name']} for {po['number']} "
          f"(PO total {alerts._money(po.get('total'), po.get('currency'))}) · raised by {who}{' — ' + rec['note'] if rec.get('note') else ''} "
          f"| Please make the payment and mark it paid through the portal (bank reference + payment slip): {alerts.po_link(po['po_id'])}")
    rows = await alerts._dispatch(kind="payment_request", pr=_pr_of(po), people=people, wa_text=wa, subject="", html="", settings=settings, email=False,
                                  notif_title=f"{ok_by} approved — please pay {rec['number']} · {po['number']}", notif_type="procurement", po=po,
                                  notif_message=f"{KINDS[rec['kind']]} {alerts._money(rec['amount'], rec.get('currency'))} to {po['supplier']['name']} — approved by {ok_by}. Attach the payment slip when you mark it paid.") if people else []
    if settings.get("notify_email", True) and people:
        lead = (f"{ok_by} has approved, please proceed with payment. The PO PDF{' and the supplier’s document are' if rec.get('file') else ' is'} attached. Once paid, open the PO, press “Mark paid”, "
                f"enter the bank reference and attach the payment slip (PDF or photo — required). Only then are {who} and {po['supplier']['name']} told, with the slip attached.")
        st = await _mail(people, f"{ok_by} has approved, please proceed with payment — {rec['number']} · {po['number']} · {po['supplier']['name']} · {alerts._money(rec['amount'], rec.get('currency'))}",
                         alerts._html(f"Approved — please proceed with payment · {po['number']}", lead, _rows(po, rec, who), "Open the purchase order", alerts.po_link(po["po_id"])), await _attach(rec, po, settings))
        for r in rows:
            r["email"] = st.get(r["employee_id"], r.get("email"))
    await db[COLL].update_one({"req_id": rec["req_id"]}, {"$set": {"notified": rows}})
    return rows


async def _tell_accounts(po: dict, rec: dict, settings: dict) -> list:
    """pt.566 — Bimal + the Accounts team hear at once that a payment was asked (WhatsApp + e-mail + bell); the Finance head approves first."""
    skip = {str((rec.get("requested_by") or {}).get("employee_id") or "")} | {str(x) for x in rec.get("approver_ids") or []}
    people = [p for p in await _people(await accounts_team_ids(settings), po) if p["employee_id"] not in skip]
    if not people:
        return []
    who = alerts._first((rec.get("requested_by") or {}).get("name") or "") or "Procurement"
    approver = ", ".join(await _names(rec.get("approver_ids") or approver_ids(settings))) or "the Finance head"
    head = f"💳 Payment asked · {rec['number']} · {po['number']} · {po['supplier']['name']}"
    lead = (f"{who} asks Accounts to pay the {_kind_text(rec)} of {alerts._money(rec['amount'], rec.get('currency'))} to {po['supplier']['name']} for {po['number']} "
            f"(PO total {alerts._money(po.get('total'), po.get('currency'))}). {approver} approves it first — then it comes to Accounts to pay.")
    link = alerts.po_link(po["po_id"])
    rows = await alerts._dispatch(kind="payment_asked_accounts", pr=_pr_of(po), people=people, wa_text=f"{head} | {lead} | {link}", subject=f"[Nishka One] {head}",
                                  html=alerts._html(head.replace("💳 ", ""), lead, _rows(po, rec, who), "Open the purchase order", link, "#0F766E"), settings=settings,
                                  notif_title=head[:80], notif_type="procurement", po=po, notif_message=lead)
    await db[COLL].update_one({"req_id": rec["req_id"]}, {"$set": {"accounts_told": rows}})
    return rows


async def _tell_buyer(po: dict, rec: dict, settings: dict, head: str, lead: str, tone: str, kind: str, exclude: str = "", attachments: Optional[list] = None) -> list:
    ids = [str((rec.get("requested_by") or {}).get("employee_id") or ""), str((po.get("created_by") or {}).get("employee_id") or "")]
    people = await _people(list(dict.fromkeys(i for i in ids if i)), po)
    if not people:
        return []
    rows = [("Payment request", rec["number"]), ("Amount", f"{alerts._money(rec['amount'], rec.get('currency'))}"), ("Supplier", po["supplier"]["name"]), ("Purchase order", po["number"])]
    html = alerts._html(head, lead, rows, "Open the purchase order", alerts.po_link(po["po_id"]), tone)
    out = await alerts._dispatch(kind=kind, pr=_pr_of(po), people=people, wa_text=f"{head} | {lead} | {alerts.po_link(po['po_id'])}", subject=f"[Nishka One] {head}",
                                 html=html, settings=settings, notif_title=head[:80], notif_type="procurement", po=po, exclude_id=exclude or None, notif_message=lead,
                                 email=not attachments)
    if attachments and settings.get("notify_email", True):  # pt.519 — the paid notice carries the payment slip
        st = await _mail([p for p in people if p["employee_id"] != exclude], f"[Nishka One] {head}", html, attachments)
        for r in out:
            r["email"] = st.get(r["employee_id"], r.get("email"))
    return out


def _supplier_mail_html(po: dict, rec: dict, settings: dict, remaining: float, slip_attached: bool) -> str:
    co = _html.escape(settings.get("company_name") or "Nishka Jewellery LLC")
    sup = po.get("supplier") or {}
    td = "padding:6px 10px;border-bottom:1px solid #eee;font-size:13px"
    rows = [("Purchase order", po.get("number")), ("Payment", f"{KINDS[rec['kind']]}{f' ({_pct(rec)}% of the PO)' if rec.get('pct') else ''}"),
            ("Amount paid", f"{alerts._money(rec['amount'], rec.get('currency'))}"), ("Paid on", alerts._ddmmyyyy(rec.get("paid_at"))), ("Bank reference", rec.get("payment_ref")),
            ("PO total", f"{alerts._money(po.get('total'), po.get('currency'))}"), ("Balance still due", f"{alerts._money(remaining, po.get('currency'))}" if remaining > 0.009 else "Nothing — the PO is fully paid")]
    trs = "".join(f"<tr><td style='{td};color:#6B7280'>{k}</td><td style='{td};font-weight:600'>{_html.escape(str(v or '—'))}</td></tr>" for k, v in rows)
    slip = "<p style='margin:12px 0 0;font-size:13px'>The bank transfer slip is attached.</p>" if slip_attached else ""
    return f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:560px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:#2E7D32;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">{co} · Payment advice</div>
    <div style="padding:20px">
      <p style="margin:0 0 10px;font-size:14px">Dear {_html.escape(sup.get('contact_person') or sup.get('name') or 'Supplier')},</p>
      <p style="margin:0 0 12px;font-size:14px">We have paid the {_html.escape(_kind_text(rec))} for our Purchase Order <b>{_html.escape(po.get('number') or '')}</b>.</p>
      <table style="border-collapse:collapse;width:100%">{trs}</table>{slip}
      <p style="margin:16px 0 0;font-size:13px">For any question about this payment, simply reply to this e-mail quoting {_html.escape(po.get('number') or '')}.</p>
      <p style="margin:14px 0 0;font-size:13px">Regards,<br/>Accounts · {co}</p>
    </div></div></body></html>"""


async def _tell_supplier(po: dict, rec: dict, settings: dict) -> dict:
    """WhatsApp note (no links) + payment-advice e-mail (slip attached) to the supplier on record."""
    from routes.email_service import send_email_with_attachments
    from routes.procurement import _hist, _now
    from routes.procurement_po_docs import _supplier_phone
    from routes.whatsapp_service import send_whatsapp_text
    out = {"at": _now(), "whatsapp": "skipped", "email": "skipped"}
    if await _is_test(po):
        out.update(whatsapp="skipped (QA PO)", email="skipped (QA PO)")
    else:
        sup_doc = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "phone": 1, "whatsapp": 1, "email": 1}) or {}
        mails = po.get("supplier_emails") or []
        from routes.procurement_po_docs import supplier_to
        to = ", ".join(await supplier_to(po))   # pt.568 — supplier card first
        phone = _supplier_phone(po, sup_doc)
        remaining = _r2(max(0.0, _r2(po.get("total")) - _r2(sum([r["amount"] async for r in db[COLL].find({"po_id": po["po_id"], "status": "paid"}, {"_id": 0, "amount": 1})]))))
        co = settings.get("company_name") or "Nishka Jewellery LLC"
        sup = po.get("supplier") or {}
        if phone:
            text = (f"Dear {sup.get('contact_person') or sup.get('name') or 'Supplier'}, {co} has paid the {_kind_text(rec)} of {alerts._money(rec['amount'], rec.get('currency'))} "
                    f"for Purchase Order {po.get('number')} on {alerts._ddmmyyyy(rec.get('paid_at'))} (bank reference {rec.get('payment_ref')}). "
                    + (f"Balance still due: {alerts._money(remaining, po.get('currency'))}. " if remaining > 0.009 else "The PO is now fully paid. ")
                    + ("The payment details have been sent to your e-mail." if to else "Thank you."))
            try:
                r = await send_whatsapp_text(phone, text, context={"module": "routes.procurement_payreq", "kind": "payment_made_supplier", "po_id": po["po_id"]})
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            out["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            out["phone"] = phone
        else:
            out["whatsapp"] = "no number on record"
        if to:
            atts = await _file_bytes(rec.get("slip"))
            try:
                r = await send_email_with_attachments([to], f"Payment made — Purchase Order {po.get('number')} · {alerts._money(rec['amount'], rec.get('currency'))} — {co}",
                                                      _supplier_mail_html(po, rec, settings, remaining, bool(atts)), atts)
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            out["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
            out["to"] = to
        else:
            out["email"] = "no e-mail on record"
    note = f"{rec['number']} payment advice → supplier: WhatsApp {out['whatsapp']} · e-mail {out['email']}"
    await db[COLL].update_one({"req_id": rec["req_id"]}, {"$set": {"supplier_notice": out}})
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(alerts.SYSTEM, "payment_advice_supplier", note)}})
    return out


async def _after_paid(po: dict, rec: dict, settings: dict, actor: dict) -> None:
    who = alerts._first((actor or {}).get("name") or "") or "Accounts"
    try:
        await _tell_buyer(po, rec, settings, f"✅ Paid · {po['number']} · {KINDS[rec['kind']]} {alerts._money(rec['amount'], rec.get('currency'))}",
                          f"{who} (Accounts) paid the {_kind_text(rec)} of {alerts._money(rec['amount'], rec.get('currency'))} to {po['supplier']['name']} · ref {rec['payment_ref']}"
                          f"{' — ' + rec['paid_note'] if rec.get('paid_note') else ''}. The payment slip is attached to the e-mail and the supplier has been told.", "#2E7D32", "payment_made",
                          exclude=str(actor.get("employee_id") or ""), attachments=await _file_bytes(rec.get("slip")))
    except Exception as e:  # noqa: BLE001
        logger.warning("[payreq] buyer notice failed: %s", e)
    try:
        await _tell_supplier(po, rec, settings)
    except Exception as e:  # noqa: BLE001
        logger.warning("[payreq] supplier notice failed: %s", e)


# ───────────────────────── decisions ─────────────────────────
async def decide(rec: dict, actor_id: str, action: str, note: str = "", via: str = "app", admin: bool = False) -> str:
    """Finance head approves / rejects (007 / SuperAdmin / admins on behalf, recorded). Returns a one-line message."""
    from routes.procurement import _audit, _hist, _now, get_settings
    from routes.procurement_po_approval import can_override
    settings = await get_settings()
    eid, note = str(actor_id), (note or "").strip()[:500]
    if rec["status"] != "requested":
        raise HTTPException(status_code=400, detail=f"{rec['number']} is already {STATUS_TEXT.get(rec['status'], rec['status'])}")
    allowed = rec.get("approver_ids") or approver_ids(settings)
    behalf = eid not in allowed
    if behalf and not (admin or await can_override(eid)):
        raise HTTPException(status_code=403, detail=f"Waiting for {', '.join(await _names(allowed)) or 'the Finance head'} to approve {rec['number']}")
    if action == "reject" and len(note) < 3:
        raise HTTPException(status_code=400, detail="A short reason is required to reject")
    me = (await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1}) or {}).get("name") or eid
    by = {"employee_id": eid, "name": me + (" (on behalf)" if behalf else "")}
    new, now = ("approved" if action == "approve" else "rejected"), _now()
    res = await db[COLL].update_one({"req_id": rec["req_id"], "status": "requested"}, {"$set": {"status": new, f"{new}_by": by, f"{new}_at": now, "decision_note": note, "decided_via": via},
                                                                                       "$push": {"history": _hist(by, new, note or f"via {via}")}})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="Someone already decided this payment — refresh the PO")
    label = f"{rec['number']} · {KINDS[rec['kind']]} {alerts._money(rec['amount'], rec.get('currency'))}"
    text = f"{label} {new} by {me}{' (on behalf)' if behalf else ''}{' — ' + note if note else ''} (via {via})"
    await db.proc_purchase_orders.update_one({"po_id": rec["po_id"]}, {"$push": {"history": _hist(by, f"payment_{new}", text)}, "$set": {"updated_at": now}})
    await _audit(by, f"payment_{new}", "purchase_order", rec["po_id"], rec.get("po_number", ""), text, rec.get("branch", ""))
    fresh = await _get_req(rec["req_id"])
    po = await db.proc_purchase_orders.find_one({"po_id": rec["po_id"]}, {"_id": 0, "history": 0})
    if action == "approve":
        payers = ", ".join(await _names(payer_ids(settings))) or "Accounts"
        alerts.kick(_ask_payer(po, fresh, settings))
        alerts.kick(_tell_buyer(po, fresh, settings, f"👍 Payment approved · {po['number']} · {alerts._money(rec['amount'], rec.get('currency'))}",
                                f"{alerts._first(me)} approved the {_kind_text(rec)} of {alerts._money(rec['amount'], rec.get('currency'))} to {po['supplier']['name']} — now with {payers} (Accounts) for payment.",
                                "#0F766E", "payment_approved", exclude=eid))
        return f"{rec['number']} approved — {payers} (Accounts) has been asked to pay {alerts._money(rec['amount'], rec.get('currency'))}."
    alerts.kick(_tell_buyer(po, fresh, settings, f"✕ Payment rejected · {po['number']} · {alerts._money(rec['amount'], rec.get('currency'))}",
                            f"{alerts._first(me)} rejected the {_kind_text(rec)} of {alerts._money(rec['amount'], rec.get('currency'))} to {po['supplier']['name']}: {note}. Ask again once it is sorted.",
                            "#B91C1C", "payment_rejected", exclude=eid))
    return f"{rec['number']} rejected — {alerts._first((rec.get('requested_by') or {}).get('name') or '') or 'the requester'} sees your reason."


def waiting_for(rec: dict, eid: str, settings: dict) -> bool:
    return rec.get("status") == "requested" and str(eid) in (rec.get("approver_ids") or approver_ids(settings))


async def summary(rec: dict) -> dict:
    po = await db.proc_purchase_orders.find_one({"po_id": rec["po_id"]}, {"_id": 0, "history": 0}) or {"po_id": rec["po_id"], "number": rec.get("po_number"), "supplier": {"name": rec.get("supplier_name")}}
    paid = _r2(sum([r["amount"] async for r in db[COLL].find({"po_id": rec["po_id"], "status": "paid"}, {"_id": 0, "amount": 1})]))
    rows = _rows(po, rec, (rec.get("requested_by") or {}).get("name") or "") + [("Paid so far", f"{alerts._money(paid, po.get('currency'))}")]
    return {"title": rec["number"], "rows": rows, "details": "", "link": alerts.po_link(rec["po_id"]), "test": await _is_test(po)}


async def mine(actor: dict, caps: dict, settings: dict) -> dict:
    """Approvals inbox: payments waiting for MY approval (Finance head) / for me to pay (Accounts)."""
    eid = str(actor.get("employee_id") or "")
    keep = {"_id": 0, "history": 0, "asked": 0, "notified": 0}
    to_approve = [r async for r in db[COLL].find({"status": "requested"}, keep).sort("requested_at", 1) if eid in (r.get("approver_ids") or approver_ids(settings))]
    to_pay = [r async for r in db[COLL].find({"status": "approved"}, keep).sort("approved_at", 1)] if eid in payer_ids(settings) or caps["own"]["finance"] else []
    to_proof = [r async for r in db[COLL].find({"status": "paid", "proof_pending": True}, keep).sort("paid_at", 1)] if eid in payer_ids(settings) or caps["own"]["finance"] else []  # pt.568
    return {"to_approve": to_approve, "to_pay": to_pay, "to_proof": to_proof}


# ───────────────────────── endpoints ─────────────────────────
@router.post("/purchase-orders/{po_id}/payment-release")
async def release_payment(po_id: str, body: ReleaseIn, request: Request):
    """pt.590 — 007 / Tharique / Bimal open the payment of a PO the supplier has not accepted yet (reason recorded)."""
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now, _who
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if str(actor.get("employee_id") or "") not in release_ids(settings):
        raise HTTPException(status_code=403, detail=f"Only {', '.join(await _names(release_ids(settings)))} can open a payment before the supplier accepts")
    if not await payment_lock(po):
        raise HTTPException(status_code=400, detail=f"The payment of {po['number']} is not locked")
    reason = (body.reason or "").strip()
    if len(reason) < 5:
        raise HTTPException(status_code=400, detail="Say why the payment is opened before the supplier accepted")
    rel = {"by": _who(actor), "at": _now(), "reason": reason[:300]}
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": {"payment_release": rel, "updated_at": _now()},
                                                               "$push": {"history": _hist(actor, "payment_released", f"Payment opened before the supplier accepted — {rel['reason']}")}})
    await _audit(actor, "payment_released", "purchase_order", po_id, po["number"], rel["reason"], po.get("branch", ""))
    return {"ok": True, "message": f"Payment opened on {po['number']} — it can now be asked for."}


@router.get("/purchase-orders/{po_id}/payment-requests")
async def list_payment_requests(po_id: str, request: Request):
    from routes.procurement import _ctx, _get_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    return await for_po(po, settings)


@router.post("/purchase-orders/{po_id}/payment-requests")
async def create_payment_request(po_id: str, body: PayReqIn, request: Request):
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now, _who, can_manage_po, next_number
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not (caps["procurement"] or caps["admin"] or await can_manage_po(po, actor, caps)):
        raise HTTPException(status_code=403, detail="Only the person who raised this PO, the category's PO owner, procurement or an admin can ask for a payment")
    if po["status"] not in PAYABLE_PO:
        raise HTTPException(status_code=400, detail="Payments can only be requested on an issued purchase order")
    if body.kind not in KINDS:
        raise HTTPException(status_code=400, detail="Payment type must be advance, balance or full")
    lock = await payment_lock(po)   # pt.590
    if lock:
        raise HTTPException(status_code=400, detail=f"{lock} Only {', '.join(await _names(release_ids(settings)))} can open it earlier.")
    summary_ = await for_po(po)
    remaining = summary_["remaining"]
    if remaining <= 0:
        raise HTTPException(status_code=400, detail="The whole PO amount is already requested or paid")
    if body.kind == "balance" and not summary_["balance_ready"]:
        raise HTTPException(status_code=400, detail="The balance can be asked once the supplier's invoice for this PO is approved")
    pct = None
    if body.kind == "advance":
        if body.pct is not None and body.pct > 0:
            pct = _r2(body.pct)
            amount = _r2(summary_["total"] * pct / 100)
        elif body.amount is not None and body.amount > 0:
            amount = _r2(body.amount)
        else:
            raise HTTPException(status_code=400, detail="Give the advance as a percentage of the PO or as an amount")
    elif body.kind == "balance":
        amount = _r2(body.amount) if body.amount is not None and body.amount > 0 else remaining
    else:
        if summary_["requested"] or summary_["paid"]:
            raise HTTPException(status_code=400, detail="A full payment is only possible when nothing has been requested yet — ask for the balance instead")
        amount = summary_["total"]
    if amount <= 0:
        raise HTTPException(status_code=400, detail="The amount must be more than zero")
    if amount > remaining + 0.01:
        raise HTTPException(status_code=400, detail=f"{alerts._money(amount, po.get('currency'))} is more than what is left on this PO ({alerts._money(remaining, po.get('currency'))})")
    approvers = approver_ids(settings)
    if not approvers:
        raise HTTPException(status_code=400, detail="No payment approver is named in Procurement → Settings — add the Finance head there first")
    file = None
    if body.file_id:
        file = await db.proc_files.find_one({"file_id": body.file_id, "deleted": {"$ne": True}}, {"_id": 0, "file_id": 1, "name": 1, "storage_path": 1, "content_type": 1, "size": 1})
        if not file:
            raise HTTPException(status_code=404, detail="The attached document was not found — upload it again")
    rec = {"req_id": str(uuid.uuid4()), "number": await next_number("PAYRQ"), "po_id": po_id, "po_number": po["number"], "pr_id": po.get("pr_id"), "pr_number": po.get("pr_number"),
           "supplier_id": po.get("supplier_id"), "supplier_name": po["supplier"]["name"], "branch": po.get("branch"), "kind": body.kind, "pct": pct, "amount": amount,
           "po_total": summary_["total"], "currency": po.get("currency", "AED"), "note": (body.note or "").strip()[:500], "file": file, "status": "requested",
           "approver_ids": approvers, "requested_by": _who(actor), "requested_at": _now(), "approved_by": None, "approved_at": None, "paid_by": None, "paid_at": None,
           "payment_ref": "", "history": [_hist(actor, "requested", f"{KINDS[body.kind]} {alerts._money(amount, po.get('currency'))}")]}
    await db[COLL].insert_one(dict(rec))
    names = ", ".join(await _names(approvers))
    label = f"{rec['number']} · {KINDS[body.kind]} {alerts._money(amount, po.get('currency'))}" + (f" ({_pct(rec)}%)" if pct else "")
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"history": _hist(actor, "payment_requested", f"{label} → {names} for approval")}, "$set": {"updated_at": _now()}})
    await _audit(actor, "payment_requested", "purchase_order", po_id, po["number"], label, po.get("branch", ""))
    alerts.kick(_ask_approver(po, rec, settings))  # WhatsApp one-tap + e-mail with the PDF in the background — the tap answers at once
    alerts.kick(_tell_accounts(po, rec, settings))  # pt.566 — Bimal + the Accounts team know at once
    return {"ok": True, "request": _clean(rec), "payments": await for_po(po, settings),
            "message": f"{label} sent to {names} for approval · Accounts told — then {', '.join(await _names(payer_ids(settings))) or 'Accounts'} pays"}


async def _get_req(req_id: str) -> dict:
    rec = await db[COLL].find_one({"req_id": req_id}, {"_id": 0})
    if not rec:
        raise HTTPException(status_code=404, detail="Payment request not found")
    return rec


async def _decide_endpoint(req_id: str, request: Request, action: str, note: str) -> dict:
    from routes.procurement import _ctx, _get_po
    actor, settings, caps = await _ctx(request)
    rec = await _get_req(req_id)
    po = await _get_po(rec["po_id"], actor, caps)
    msg = await decide(rec, str(actor.get("employee_id") or ""), action, note, "app", admin=bool(caps["admin"]))
    return {"ok": True, "message": msg, "request": await _get_req(req_id), "payments": await for_po(po, settings)}


@router.post("/payment-requests/{req_id}/approve")
async def approve_request(req_id: str, body: NoteIn, request: Request):
    return await _decide_endpoint(req_id, request, "approve", body.note or "")


@router.post("/payment-requests/{req_id}/reject")
async def reject_request(req_id: str, body: NoteIn, request: Request):
    return await _decide_endpoint(req_id, request, "reject", body.note or "")


@router.post("/payment-requests/{req_id}/paid")
async def mark_paid(req_id: str, body: PaidIn, request: Request):
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now, _who, in_pay_scope, pay_scope, settle_invoice
    actor, settings, caps = await _ctx(request)
    if not can_pay(actor, caps, settings):
        raise HTTPException(status_code=403, detail="Only Accounts or an admin can record a payment")
    rec = await _get_req(req_id)
    if not in_pay_scope(await pay_scope(actor, caps), po_id=rec.get("po_id")):   # pt.555
        raise HTTPException(status_code=403, detail="You pay only the POs of your own categories — Accounts pays this one")
    if rec["status"] == "requested":
        raise HTTPException(status_code=400, detail=f"{rec['number']} still waits for {', '.join(await _names(rec.get('approver_ids') or approver_ids(settings))) or 'the Finance head'}'s approval")
    if rec["status"] != "approved":
        raise HTTPException(status_code=400, detail=f"This request is already {STATUS_TEXT.get(rec['status'], rec['status'])}")
    po = await _get_po(rec["po_id"], actor, caps)
    if po.get("is_bill"):   # pt.560 — same bank check as paying the bill's invoice directly
        from routes.procurement_bankcheck import state as bank_state
        inv = await db.proc_invoices.find_one({"po_id": po["po_id"], "bank_on_bill": {"$nin": [None, {}]}}, {"_id": 0, "supplier_id": 1, "bank_on_bill": 1, "bank_verified": 1})
        if inv and (await bank_state(inv.get("supplier_id"), inv["bank_on_bill"], inv.get("bank_verified")))["needs_check"]:
            raise HTTPException(status_code=400, detail="The bank on this bill differs from the supplier's card — confirm the new details with the supplier by phone first")
    later = bool(body.later) and not (body.payment_ref or "").strip() and not body.file_id
    ref, slip = ("", None) if later else await _ref_and_slip(body)
    paid_at = (body.paid_at or "").strip() or _now()
    res = await db[COLL].update_one({"req_id": req_id, "status": "approved"}, {"$set": {"status": "paid", "paid_by": _who(actor), "paid_at": paid_at, "payment_ref": ref,
                                                                                         "paid_note": (body.note or "").strip()[:300], "slip": slip, "proof_pending": later},
                                                                                "$push": {"history": _hist(actor, "paid", "reference + slip to follow" if later else ref)}})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="This payment was just recorded by someone else — refresh the PO")
    label = f"{rec['number']} · {KINDS[rec['kind']]} {alerts._money(rec['amount'], rec.get('currency'))} paid · " + ("reference + slip to follow" if later else f"ref {ref}")
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(actor, "payment_made", label)}, "$set": {"updated_at": _now()}})
    await _audit(actor, "payment_made", "purchase_order", po["po_id"], po["number"], label, po.get("branch", ""))
    payments = await for_po(po, settings)
    settled = []
    if payments["paid"] >= payments["total"] - 0.01:  # fully paid → the approved supplier invoices are settled (bill cleared → request closed)
        async for inv in db.proc_invoices.find({"po_id": po["po_id"], "status": "approved"}, {"_id": 0}):
            await settle_invoice(inv, actor, settings, ref or PROOF_TBC, paid_at, f"Paid through {rec['number']}")
            settled.append(inv["number"])
    fresh = await _get_req(req_id)
    buyer = alerts._first((rec.get("requested_by") or {}).get("name") or "") or "the buyer"
    if later:
        return {"ok": True, "request": fresh, "payments": payments, "settled_invoices": settled,
                "message": f"Marked paid — add the bank reference + slip to send the payment advice to {buyer} and {po['supplier']['name']}"}
    alerts.kick(_after_paid(po, fresh, settings, actor))
    return {"ok": True, "request": fresh, "payments": payments, "settled_invoices": settled,
            "message": f"Marked paid — {buyer} and {po['supplier']['name']} are being told (WhatsApp + e-mail)" + (f" · invoice {', '.join(settled)} settled" if settled else "")}


PROOF_TBC = "reference to follow"


async def _ref_and_slip(body: PaidIn) -> tuple:
    ref = (body.payment_ref or "").strip()[:120]
    if not ref:
        raise HTTPException(status_code=400, detail="Enter the bank / transfer reference")
    if not body.file_id:  # pt.519 — the payment slip is required; it goes to the buyer and the supplier
        raise HTTPException(status_code=400, detail="Attach the payment slip (PDF or photo of the transfer) before marking it paid")
    slip = await db.proc_files.find_one({"file_id": body.file_id, "deleted": {"$ne": True}}, {"_id": 0, "file_id": 1, "name": 1, "storage_path": 1, "content_type": 1, "size": 1})
    if not slip:
        raise HTTPException(status_code=404, detail="The payment slip was not found — upload it again")
    return ref, slip


@router.post("/payment-requests/{req_id}/proof")
async def add_proof(req_id: str, body: PaidIn, request: Request):
    """pt.568 — after a one-tap 'Paid': the bank reference + slip → the buyer and the supplier get the payment advice with the slip."""
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now, in_pay_scope, pay_scope
    actor, settings, caps = await _ctx(request)
    if not can_pay(actor, caps, settings):
        raise HTTPException(status_code=403, detail="Only Accounts or an admin can record a payment")
    rec = await _get_req(req_id)
    if not in_pay_scope(await pay_scope(actor, caps), po_id=rec.get("po_id")):
        raise HTTPException(status_code=403, detail="You pay only the POs of your own categories — Accounts pays this one")
    if rec["status"] != "paid" or not rec.get("proof_pending"):
        raise HTTPException(status_code=400, detail="This payment already has its reference and slip")
    ref, slip = await _ref_and_slip(body)
    res = await db[COLL].update_one({"req_id": req_id, "proof_pending": True}, {"$set": {"payment_ref": ref, "slip": slip, "proof_pending": False, "proof_at": _now(),
                                                                                          **({"paid_note": body.note.strip()[:300]} if (body.note or "").strip() else {})},
                                                                                 "$push": {"history": _hist(actor, "proof_added", ref)}})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="The reference was just added by someone else — refresh the PO")
    po = await _get_po(rec["po_id"], actor, caps)
    await db.proc_invoices.update_many({"po_id": po["po_id"], "status": "paid", "payment_ref": PROOF_TBC}, {"$set": {"payment_ref": ref}})
    label = f"{rec['number']} · reference {ref} + payment slip added"
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(actor, "payment_proof_added", label)}, "$set": {"updated_at": _now()}})
    await _audit(actor, "payment_proof_added", "purchase_order", po["po_id"], po["number"], label, po.get("branch", ""))
    fresh = await _get_req(req_id)
    alerts.kick(_after_paid(po, fresh, settings, actor))
    buyer = alerts._first((rec.get("requested_by") or {}).get("name") or "") or "the buyer"
    return {"ok": True, "request": fresh, "payments": await for_po(po, settings), "message": f"Reference + slip saved — {buyer} and {po['supplier']['name']} are being told (WhatsApp + e-mail)"}


@router.post("/payment-requests/{req_id}/cancel")
async def cancel_request(req_id: str, body: NoteIn, request: Request):
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now
    actor, settings, caps = await _ctx(request)
    rec = await _get_req(req_id)
    mine_ = str((rec.get("requested_by") or {}).get("employee_id")) == str(actor.get("employee_id"))
    if not (caps["procurement"] or caps["admin"] or can_pay(actor, caps, settings) or mine_):
        raise HTTPException(status_code=403, detail="Only procurement, Accounts or the person who raised it can withdraw a payment request")
    if rec["status"] not in OPEN:
        raise HTTPException(status_code=400, detail=f"This request is already {STATUS_TEXT.get(rec['status'], rec['status'])}")
    po = await _get_po(rec["po_id"], actor, caps)
    note = (body.note or "").strip()[:300]
    await db[COLL].update_one({"req_id": req_id}, {"$set": {"status": "cancelled", "cancelled_at": _now(), "cancel_note": note}, "$push": {"history": _hist(actor, "cancelled", note)}})
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(actor, "payment_request_withdrawn", f"{rec['number']}{' — ' + note if note else ''}")}, "$set": {"updated_at": _now()}})
    await _audit(actor, "payment_request_withdrawn", "purchase_order", po["po_id"], po["number"], rec["number"], po.get("branch", ""))
    return {"ok": True, "request": await _get_req(req_id), "payments": await for_po(po, settings)}


@router.get("/payment-requests")
async def list_all(request: Request, status: str = "open", limit: int = 200):
    """Accounts' worklist (Supplier invoices page) — finance / payers / approvers / procurement / admin; store heads see their own stores."""
    from routes.procurement import _ctx, pay_scope
    actor, settings, caps = await _ctx(request)
    pay, ok = can_pay(actor, caps, settings), can_approve(actor, caps, settings)
    if not (pay or ok or caps["procurement"] or caps["manager"]):
        raise HTTPException(status_code=403, detail="Payment requests are for Accounts and procurement")
    q = {} if status == "all" else {"status": {"$in": list(OPEN)}} if status == "open" else {"status": status}
    if not (caps["all_branches"] or pay or ok):
        q["branch"] = {"$in": [str(b).upper() for b in [actor.get("branch_id")] + list(actor.get("assigned_branches") or []) if b]}
    ps = await pay_scope(actor, caps)
    if ps is not None:   # pt.555 — Marketing payer: Marketing POs only
        q["po_id"] = {"$in": ps["po_ids"]}
    rows = [_clean(r) async for r in db[COLL].find(q, {"history": 0, "asked": 0}).sort("requested_at", -1).limit(max(1, min(limit, 1000)))]
    now = datetime.now(timezone.utc)
    for r in rows:   # pt.567 — working days at the current step (asked → approval · approved → payment)
        since = r.get("requested_at") if r["status"] == "requested" else r.get("approved_at") if r["status"] == "approved" else None
        r["waiting_wd"] = working_days_since(since, now) if since else None
    if status == "open":
        rows.sort(key=lambda r: -(r["waiting_wd"] or 0))
    return {"rows": rows, "can_pay": pay, "can_approve": ok, "approver_names": await _names(approver_ids(settings)), "payer_names": await _names(payer_ids(settings)),
            "open_total": _r2(sum(r["amount"] for r in rows if r["status"] in OPEN))}


# ───────────────────────── pt.518 — reminders: every 3 working days (Mon–Sat), 10:00–19:00 UAE, e-mail only ─────────────────────────
REMIND_WD = 3
REMIND_WINDOW = (10, 19)   # pt.569 — owner rule: every morning reminder from 10:00 UAE, Mon–Sat


def _uae(dt) -> datetime:
    d = datetime.fromisoformat(str(dt).replace("Z", "+00:00")) if not isinstance(dt, datetime) else dt
    d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone(timedelta(hours=4)))


def working_days_since(start, now) -> int:
    """Mon–Sat days after `start`'s UAE date up to and including `now`'s UAE date (Sunday off)."""
    d, end, n = _uae(start).date(), _uae(now).date(), 0
    while d < end:
        d += timedelta(days=1)
        n += d.weekday() != 6
    return n


def in_remind_window(now) -> bool:
    u = _uae(now)
    return u.weekday() != 6 and REMIND_WINDOW[0] <= u.hour < REMIND_WINDOW[1]


async def run_payment_reminders(force: bool = False, dry_run: bool = False, now=None, req_ids: Optional[list] = None) -> dict:
    """Hourly from the procurement scheduler: a request waiting 3+ working days for the Finance head's approval (or, once approved, for
    Accounts to pay) → e-mail to them with the buyer copied; again every 3 working days while it waits. Only 10:00–19:00 UAE, never Sunday."""
    from routes import approval_engine
    from routes.procurement import get_settings
    now = now or datetime.now(timezone.utc)
    if not force and not in_remind_window(now):
        return {"skipped": "outside 10:00–19:00 UAE / Sunday", "sent": 0}
    settings, out, sent = await get_settings(), [], 0
    q = {"status": {"$in": list(OPEN)}, **({"req_id": {"$in": list(req_ids)}} if req_ids else {})}
    async for rec in db[COLL].find(q, {"_id": 0, "history": 0, "asked": 0, "notified": 0}):
        stage = rec["status"]
        start = rec.get("requested_at") if stage == "requested" else rec.get("approved_at")
        last = ((rec.get("last_reminder") or {}).get(stage) or {}).get("at")
        waited = working_days_since(start, now) if start else 0
        if waited < REMIND_WD or (last and working_days_since(last, now) < REMIND_WD):
            continue
        po = await db.proc_purchase_orders.find_one({"po_id": rec["po_id"]}, {"_id": 0, "history": 0})
        if not po:
            continue
        ids = (rec.get("approver_ids") or approver_ids(settings)) if stage == "requested" else payer_ids(settings)
        to = await _people(ids, po)
        cc = [p for p in await _people([str((rec.get("requested_by") or {}).get("employee_id") or "")], po) if p.get("email") and p["employee_id"] not in ids]
        n = len([x for x in rec.get("reminders") or [] if x.get("stage") == stage]) + 1
        row = {"req_id": rec["req_id"], "number": rec["number"], "stage": stage, "n": n, "waited_wd": waited, "to": [p["employee_id"] for p in to], "cc": [p["employee_id"] for p in cc]}
        if dry_run:
            out.append(row)
            continue
        who = alerts._first((rec.get("requested_by") or {}).get("name") or "") or "Procurement"
        what = "waiting for your approval" if stage == "requested" else "approved and waiting for payment"
        head = f"⏳ Reminder #{n} · Supplier payment {what} · {rec['number']}"
        lead = (f"{rec['number']} — the {_kind_text(rec)} of {alerts._money(rec['amount'], rec.get('currency'))} to {po['supplier']['name']} for {po['number']} has been {what} for {waited} working days."
                + (" Please approve or reject it." if stage == "requested" else " Once paid, open the PO and press “Mark paid” with the bank reference."))
        status = {}
        for p in [x for x in to if x.get("email")]:
            html = alerts._html(head.replace("⏳ ", ""), lead, _rows(po, rec, who), "Open the purchase order", alerts.po_link(po["po_id"]), "#B45309")
            if stage == "requested":
                link = await approval_engine._link(KIND, rec["req_id"], "", p["employee_id"], "email")
                html = html.replace("</body>", f"<div style='max-width:560px;margin:0 auto 24px;padding:0 20px'>{approval_engine._buttons(link)}</div></body>")
            from routes.email_service import send_email_with_attachments
            try:
                res = await send_email_with_attachments([p["email"]], f"[Nishka One] {head} — {po['number']} · {po['supplier']['name']}", html, [], cc=[c["email"] for c in cc] or None)
            except Exception as e:  # noqa: BLE001
                res = {"success": False, "error": str(e)}
            status[p["employee_id"]] = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else f"failed: {res.get('error') or 'unknown'}"
        row["email"] = status or "nobody to e-mail"
        row["at"] = now.isoformat()
        await db[COLL].update_one({"req_id": rec["req_id"]}, {"$set": {f"last_reminder.{stage}": {"at": row["at"], "n": n}}, "$push": {"reminders": {k: row[k] for k in ("stage", "n", "at", "to", "cc", "email", "waited_wd")}}})
        out.append(row)
        sent += 1
    return {"sent": sent, "dry_run": dry_run, "results": out}


class RunIn(BaseModel):
    dry_run: Optional[bool] = True


@router.post("/payment-requests/run-reminders")
async def run_reminders_now(body: RunIn, request: Request):
    """Admins: run the payment reminders now (dry run by default — shows who would be e-mailed)."""
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_payment_reminders(force=True, dry_run=body.dry_run is not False)


# ───────────────────────── pt.566 — PO issued → the requester is reminded to ask Accounts for the payment ─────────────────────────
NUDGE_PO = ("issued", "partially_received", "received")
BACKFILL_KEY = "pay_nudge_backfill_pt566"


def nudge_target(po: dict, pr: Optional[dict] = None) -> str:
    """Who asks for the payment: the requester (Helpdesk-born requests: whoever raised the PO — the ticket raiser does not pay suppliers)."""
    rq, cb = str((po.get("requested_by") or {}).get("employee_id") or ""), str((po.get("created_by") or {}).get("employee_id") or "")
    eid = cb if (pr or {}).get("ticket_number") else (rq if rq and rq != "system" else cb)
    return "" if eid == "system" else eid


def _pay_link(po_id: str) -> str:
    return alerts.po_link(po_id) + "%3Fask%3Dpay"   # opens the PO with the "Ask for payment" form


async def nudge_requester(po: dict, settings: Optional[dict] = None, pr: Optional[dict] = None, backfill: bool = False) -> dict:
    """WhatsApp + e-mail + bell to the requester: the PO is issued — when the payment is due, press “Ask for payment” on the PO.
    Sent even when the requester issued the PO himself (that is the usual case). Recorded on the PO (`pay_nudge`) — never twice."""
    from routes.procurement import _hist, _now, get_settings
    settings = settings or await get_settings()
    if pr is None:
        pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "ticket_number": 1}) or {}
    eid = nudge_target(po, pr)
    people = await _people([eid], po) if eid else []
    out = {"at": _now(), "to": eid, "backfill": backfill}
    if not people:
        out["status"] = "no requester to tell"
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"pay_nudge": out}})
        return out
    p = people[0]
    approver = ", ".join(await _names(approver_ids(settings))) or "the Finance head"
    payer = ", ".join(await _names(payer_ids(settings))) or "Accounts"
    total = alerts._money(po.get("total"), po.get("currency"))
    head = f"💳 {'Reminder · ' if backfill else ''}{po['number']} is issued — ask Accounts for the payment"
    lead = (f"Hi {alerts._first(p.get('name'))}, your purchase order {po['number']} to {po['supplier']['name']} ({total}) is issued. When the payment is due — an advance, "
            f"the full amount, or the balance once the supplier's invoice is approved — open the PO and press “Ask for payment”. {payer} and the Accounts team are told "
            f"at once, {approver} approves, then {payer} pays and the supplier gets the payment advice."
            + (" Payment opens once the supplier accepts the PO (or the goods / service are received)." if await payment_lock(po) else ""))   # pt.590
    rows = [("Purchase order", po["number"]), ("Supplier", po["supplier"]["name"]), ("PO total", total), ("Payment terms", po.get("payment_terms") or "—"),
            ("Store", po.get("branch") or "—"), ("Request", po.get("pr_number") or "—")]
    link = _pay_link(po["po_id"])
    res = await alerts._dispatch(kind="po_pay_nudge", pr=_pr_of(po), people=[p], wa_text=f"{head} | {lead} | {link}", subject=f"[Nishka One] {head}",
                                 html=alerts._html(head.replace("💳 ", ""), lead, rows, "Ask for payment", link, "#0F766E"), settings=settings,
                                 notif_title=head[:80], notif_type="procurement", po=po, notif_message=lead)
    r = res[0] if res else {}
    out.update(name=p.get("name") or "", whatsapp=r.get("whatsapp"), email=r.get("email"), status="sent")
    note = (f"{alerts._first(p.get('name'))} reminded to ask Accounts for the payment{' (one-time reminder for POs issued earlier)' if backfill else ''}"
            f" — WhatsApp {r.get('whatsapp') or '—'} · e-mail {r.get('email') or '—'}")
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"pay_nudge": out}, "$push": {"history": _hist(alerts.SYSTEM, "pay_nudge", note)}})
    return out


async def after_issue(po: dict, pr: Optional[dict], actor: dict, settings: dict) -> None:
    """issue_po → the requester's reminder (it also says the PO is issued); anyone else on the request still hears the usual 'PO issued'."""
    try:
        target = nudge_target(po, pr)
        if pr and (pr.get("ticket_number") or target != str((pr.get("requested_by") or {}).get("employee_id") or "")):
            await alerts.notify_requester(pr, "po_issued", actor, settings, po["supplier"]["name"])
        await nudge_requester(po, settings, pr=pr or {})
    except Exception as e:  # noqa: BLE001
        logger.warning("[payreq] issue reminder failed for %s: %s", po.get("number"), e)


async def backfill_candidates() -> list:
    """Open issued POs (not bills, not QA) with nothing asked or paid yet and no reminder sent."""
    out = []
    async for po in db.proc_purchase_orders.find({"status": {"$in": list(NUDGE_PO)}, "is_bill": {"$ne": True}, "pay_nudge": None}, {"_id": 0, "history": 0}).sort("issued_at", 1):
        if _r2(po.get("total")) <= 0 or await _is_test(po) or await db[COLL].count_documents({"po_id": po["po_id"], "status": {"$in": ["requested", "approved", "paid"]}}):
            continue
        out.append(po)
    return out


async def run_pay_nudge_backfill(dry_run: bool = False, force: bool = False, now=None) -> dict:
    """Owner choice: ONE reminder for the POs issued before this feature. Hourly loop on the live server (10:00–19:00 UAE, not Sunday);
    the marker in proc_flags keeps it to a single run (claimed before sending)."""
    from pymongo.errors import DuplicateKeyError
    from routes.procurement import get_settings
    now = now or datetime.now(timezone.utc)
    done = await db.proc_flags.find_one({"_id": BACKFILL_KEY}, {"_id": 0})
    if not dry_run:
        if done:
            return {"skipped": "already ran", "ran": done}
        if not force and not in_remind_window(now):
            return {"skipped": "outside 10:00–19:00 UAE / Sunday"}
        try:
            await db.proc_flags.insert_one({"_id": BACKFILL_KEY, "at": now.isoformat()})
        except DuplicateKeyError:
            return {"skipped": "already ran"}
    settings, rows = await get_settings(), []
    for po in await backfill_candidates():
        pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "ticket_number": 1}) or {}
        row = {"po_id": po["po_id"], "number": po["number"], "supplier": po["supplier"]["name"], "to": nudge_target(po, pr),
               "name": (po.get("requested_by") or {}).get("name") or ""}
        if not dry_run:
            res = await nudge_requester(po, settings, pr=pr, backfill=True)
            row.update(status=res.get("status"), whatsapp=res.get("whatsapp"), email=res.get("email"))
        rows.append(row)
    if not dry_run:
        await db.proc_flags.update_one({"_id": BACKFILL_KEY}, {"$set": {"sent": len(rows), "rows": rows}})
    return {"dry_run": dry_run, "count": len(rows), "rows": rows, "ran": done}


async def pr_hint(pr: dict, actor: dict, caps: dict, settings: dict) -> Optional[dict]:
    """Request page: its PO is issued → where to ask Accounts for the payment (bills have their own note)."""
    if not pr.get("po_id") or pr.get("request_type") == "bill":
        return None
    po = await db.proc_purchase_orders.find_one({"po_id": pr["po_id"]}, {"_id": 0, "history": 0})
    if not po or po.get("status") not in PAYABLE_PO or po.get("is_bill"):
        return None
    from routes.procurement import can_manage_po
    s = await for_po(po, settings)
    return {"po_id": po["po_id"], "number": po["number"], "status": po["status"], "supplier": po["supplier"]["name"], "currency": po.get("currency") or "AED",
            "total": s["total"], "paid": s["paid"], "requested": s["requested"], "remaining": s["remaining"],
            "can_request": s["remaining"] > 0 and bool(caps["procurement"] or caps["admin"] or await can_manage_po(po, actor, caps)),
            "open": [{"number": r["number"], "status": r["status"], "amount": r["amount"]} for r in s["rows"] if r["status"] in OPEN],
            "approver_names": s["approver_names"], "payer_names": s["payer_names"], "accounts_names": s["accounts_names"], "nudge": po.get("pay_nudge"),
            "payment_due_date": po.get("payment_due_date"), "locked": await payment_lock(po)}   # pt.590


class BackfillIn(BaseModel):
    dry_run: Optional[bool] = True


@router.post("/pay-nudges/backfill")
async def pay_nudge_backfill(body: BackfillIn, request: Request):
    """Admins: who gets the one-time 'ask Accounts for the payment' reminder (dry run by default); dry_run=false sends it now (once ever)."""
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_pay_nudge_backfill(dry_run=body.dry_run is not False, force=True)
