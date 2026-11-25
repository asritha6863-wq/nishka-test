"""pt.518 — (1) Paid vs unpaid board for Accounts, grouped by supplier: advances paid, other payments, balance due, payments waiting for
approval / to be paid, supplier invoices waiting. (2) Supplier payment statement per PO: PDF of every payment made + balance left,
e-mailed to the supplier (PDF attached) with a WhatsApp note from the company number (no links)."""
import html as _html
import re
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from database import db
from helpers import proc_fx as fx  # pt.544
from routes import procurement_alerts as alerts
from routes import procurement_payreq as payreq
from routes import procurement_po_docs as po_docs  # pt.552 — company seal

router = APIRouter(prefix="/api/procurement", tags=["procurement-payments-board"])
INV_WAITING = ("matched", "mismatch", "approved")


def can_board(actor: dict, caps: dict, settings: dict) -> bool:
    return bool(payreq.can_pay(actor, caps, settings) or payreq.can_approve(actor, caps, settings) or caps["procurement"] or caps["admin"])


def _r2(v) -> float:
    return round(float(v or 0) + 1e-9, 2)


async def _po_rows(extra: Optional[dict] = None) -> tuple:
    """Every payable PO → (po, row) with paid / balance / waiting money, plus bills without a PO (shared by the board and the calendar)."""
    proj = {"_id": 0, "po_id": 1, "number": 1, "supplier": 1, "supplier_id": 1, "branch": 1, "total": 1, "status": 1, "issued_at": 1, "created_at": 1, "pr_id": 1, "currency": 1, "fx_per_aed": 1, **(extra or {})}
    pos = [p async for p in db.proc_purchase_orders.find({"status": {"$in": list(payreq.PAYABLE_PO)}}, proj)]
    ids = [p["po_id"] for p in pos]
    reqs, invs = {}, {}
    async for r in db.proc_payment_requests.find({"po_id": {"$in": ids}}, {"_id": 0, "po_id": 1, "kind": 1, "amount": 1, "status": 1}):
        reqs.setdefault(r["po_id"], []).append(r)
    loose = []
    async for i in db.proc_invoices.find({"$or": [{"po_id": {"$in": ids}}, {"po_id": {"$in": [None, ""]}, "status": {"$in": list(INV_WAITING)}}]},
                                         {"_id": 0, "inv_id": 1, "po_id": 1, "pr_id": 1, "number": 1, "status": 1, "total": 1, "supplier_name": 1, "supplier_id": 1, "branch": 1,
                                          "currency": 1, "fx_per_aed": 1, "total_aed": 1}):
        (invs.setdefault(i["po_id"], []) if i.get("po_id") else loose).append(i)
    out = []
    for p in pos:
        rs, iv = reqs.get(p["po_id"], []), invs.get(p["po_id"], [])
        adv = _r2(sum(r["amount"] for r in rs if r["status"] == "paid" and r["kind"] == "advance"))
        other = _r2(sum(r["amount"] for r in rs if r["status"] == "paid" and r["kind"] != "advance"))
        inv_paid = _r2(sum(i.get("total") or 0 for i in iv if i["status"] == "paid"))
        paid = max(_r2(adv + other), inv_paid)  # older POs were settled straight on the invoice
        if inv_paid > adv + other:
            other = _r2(paid - adv)
        total = _r2(p.get("total"))
        wait_inv = [i for i in iv if i["status"] in INV_WAITING]
        out.append((p, {"po_id": p["po_id"], "number": p["number"], "branch": p.get("branch"), "status": p["status"], "pr_id": p.get("pr_id"), "total": total, "advances_paid": adv,
                        "other_paid": other, "paid": paid, "balance_due": _r2(max(0.0, total - paid)), "awaiting_approval": _r2(sum(r["amount"] for r in rs if r["status"] == "requested")),
                        "to_pay": _r2(sum(r["amount"] for r in rs if r["status"] == "approved")), "invoices_waiting": len(wait_inv),
                        "invoices_waiting_amount": _r2(sum(i.get("total") or 0 for i in wait_inv)), "issued_at": p.get("issued_at") or p.get("created_at"),
                        "currency": fx.norm(p.get("currency")), "fx_per_aed": float(p.get("fx_per_aed") or 1)}))   # pt.544 — amounts in the PO currency
    return out, loose


async def _board_ctx(request: Request) -> tuple:
    """(settings, pay scope) — pt.555: a payer outside Finance sees only her categories' POs and bills (None = everything)."""
    from routes.procurement import _ctx, pay_scope
    from routes.procurement_pages import page_ok
    actor, settings, caps = await _ctx(request)
    if not await page_ok(actor, caps, settings, "/payments-board", "/payments-calendar"):   # pt.564 — default = can_board, or ticked per person
        raise HTTPException(status_code=403, detail="The payments board is for Accounts, the Finance head, procurement and admins")
    return settings, await pay_scope(actor, caps)


def _scoped(po_rows: list, loose: list, ps: Optional[dict]) -> tuple:
    if ps is None:
        return po_rows, loose
    return [(p, r) for p, r in po_rows if p["po_id"] in ps["po_ids"]], [i for i in loose if i.get("pr_id") in ps["pr_ids"]]


@router.get("/payments/board")
async def payments_board(request: Request, show: str = "open"):
    """show=open → suppliers with a balance due or anything waiting · show=all → every supplier with an issued PO."""
    settings, ps = await _board_ctx(request)
    po_rows, loose = _scoped(*await _po_rows(), ps)
    groups = {}

    keys = ("po_value", "advances_paid", "other_paid", "paid", "balance_due", "awaiting_approval", "to_pay", "invoices_waiting_amount")

    def _g(sid, name, cur="AED"):   # pt.544 — one row per supplier AND currency (a USD supplier's money is never added to dirhams)
        key = f"{sid or (name or '—').strip().upper()}|{cur}"
        return groups.setdefault(key, {"supplier_id": sid, "supplier": name or "—", "currency": cur, "pos": [], "po_count": 0, "po_value": 0.0, "advances_paid": 0.0, "other_paid": 0.0, "paid": 0.0,
                                       "balance_due": 0.0, "awaiting_approval": 0.0, "to_pay": 0.0, "invoices_waiting": 0, "invoices_waiting_amount": 0.0, "aed": {k: 0.0 for k in keys}})

    for p, row in po_rows:
        g = _g(p.get("supplier_id"), (p.get("supplier") or {}).get("name"), row["currency"])
        g["pos"].append(row)
        for k in ("advances_paid", "other_paid", "paid", "balance_due", "awaiting_approval", "to_pay", "invoices_waiting_amount"):
            g[k] = _r2(g[k] + row[k])
        g["invoices_waiting"] += row["invoices_waiting"]
        g["po_count"] += 1
        g["po_value"] = _r2(g["po_value"] + row["total"])
        for k in keys:
            g["aed"][k] = _r2(g["aed"][k] + fx.to_aed(row["total" if k == "po_value" else k], row["currency"], row["fx_per_aed"]))
    for i in loose:  # bills without a PO still count as invoices waiting for that supplier (pt.555 — in the bill's own currency)
        g = _g(i.get("supplier_id"), i.get("supplier_name"), fx.norm(i.get("currency")))
        g["invoices_waiting"] += 1
        g["invoices_waiting_amount"] = _r2(g["invoices_waiting_amount"] + _r2(i.get("total")))
        g["aed"]["invoices_waiting_amount"] = _r2(g["aed"]["invoices_waiting_amount"] + (_r2(i["total_aed"]) if i.get("total_aed") is not None else fx.to_aed(i.get("total"), i.get("currency"), i.get("fx_per_aed"))))
    rows = list(groups.values())
    if show != "all":
        rows = [g for g in rows if g["balance_due"] > 0.009 or g["awaiting_approval"] or g["to_pay"] or g["invoices_waiting"]]
    for g in rows:
        g["pos"].sort(key=lambda r: (-r["balance_due"], r["number"]))
    rows.sort(key=lambda g: (-g["balance_due"], g["supplier"]))
    totals = {k: _r2(sum(g["aed"][k] for g in rows)) for k in keys}   # AED (USD / INR rows converted at each PO's own rate)
    totals.update(suppliers=len(rows), po_count=sum(g["po_count"] for g in rows), invoices_waiting=sum(g["invoices_waiting"] for g in rows))
    return {"rows": rows, "totals": totals, "show": show, "approver_names": await payreq._names(payreq.approver_ids(settings)), "payer_names": await payreq._names(payreq.payer_ids(settings))}


# ───────────────────────── pt.519 — supplier payment calendar ─────────────────────────
def _day(v) -> Optional[date]:
    s = str(v or "").strip()[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        m = re.match(r"(\d{2})/(\d{2})/(\d{4})", s)
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


@router.get("/payments/calendar")
async def payments_calendar(request: Request, weeks: int = 12):
    """Balances falling due week by week (Mon–Sun, UAE): due date = delivery date + credit days. Delivery = the last goods receipt, else the PO's
    expected delivery date (shown as 'expected'). Overdue balances first; POs with no delivery date at all are listed apart."""
    from routes.procurement import _credit_days
    _, ps = await _board_ctx(request)
    weeks = max(1, min(int(weeks or 12), 26))
    po_rows, _ = _scoped(*await _po_rows({"expected_delivery": 1, "credit_days": 1, "payment_terms": 1}), ps)
    open_rows = [(p, r) for p, r in po_rows if r["balance_due"] > 0.009]
    ids = [p["po_id"] for p, _ in open_rows]
    grn = {g["_id"]: g["last"] for g in await db.proc_grns.aggregate([{"$match": {"po_id": {"$in": ids}}}, {"$group": {"_id": "$po_id", "last": {"$max": "$received_at"}}}]).to_list(5000)} if ids else {}
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    monday = today - timedelta(days=today.weekday())
    buckets = [{"key": f"w{n}", "start": (monday + timedelta(weeks=n)).isoformat(), "end": (monday + timedelta(weeks=n, days=6)).isoformat(), "items": []} for n in range(weeks)]
    overdue, later, undated = {"key": "overdue", "items": []}, {"key": "later", "items": []}, {"key": "undated", "items": []}
    for p, r in open_rows:
        received = _day(grn.get(p["po_id"]))
        expected = _day(p.get("expected_delivery"))
        delivery, basis = (received, "delivered") if received else (expected, "expected") if expected else (None, None)
        try:
            credit = int(float(p["credit_days"]))
        except (KeyError, TypeError, ValueError):
            credit = _credit_days(p.get("payment_terms") or "")
        item = {**r, "supplier": (p.get("supplier") or {}).get("name") or "—", "supplier_id": p.get("supplier_id"), "delivery_date": delivery.isoformat() if delivery else None,
                "delivery_basis": basis, "credit_days": credit, "payment_terms": p.get("payment_terms") or "", "due_date": None}
        if not delivery:
            undated["items"].append(item)
            continue
        due = delivery + timedelta(days=credit)
        item["due_date"] = due.isoformat()
        idx = (due - monday).days // 7
        (overdue if due < today else buckets[idx] if idx < weeks else later)["items"].append(item)
    for b in [overdue, *buckets, later, undated]:
        b["items"].sort(key=lambda x: (x["due_date"] or "9999", -x["balance_due"]))
        b["total"] = _r2(sum(fx.to_aed(x["balance_due"], x["currency"], x["fx_per_aed"]) for x in b["items"]))   # AED
        b["count"] = len(b["items"])
    return {"today": today.isoformat(), "weeks": buckets, "overdue": overdue, "later": later, "undated": undated,
            "totals": {"balance_due": _r2(sum(fx.to_aed(r["balance_due"], r["currency"], r["fx_per_aed"]) for _, r in open_rows)), "pos": len(open_rows), "overdue": overdue["total"],
                       "next_4_weeks": _r2(sum(b["total"] for b in buckets[:4]))}}


# ───────────────────────── supplier payment statement ─────────────────────────
async def _statement(po: dict, settings: dict, actor: dict) -> tuple:
    from helpers.payment_statement_pdf import build_statement_pdf
    from routes.procurement import po_pdf_context
    base = await po_pdf_context(po, settings)
    paid = [r async for r in db.proc_payment_requests.find({"po_id": po["po_id"], "status": "paid"}, {"_id": 0}).sort("paid_at", 1)]
    total = _r2(po.get("total"))
    done = _r2(sum(r["amount"] for r in paid))
    ctx = {"print_date": base["print_date"], "company": base["company"], "logo": base["logo"], "supplier": base["supplier"], "prepared_by": actor.get("name") or "",
           "po": {**base["po"], "payment_terms": po.get("payment_terms") or "", "total": total},
           "payments": [{"date": alerts._ddmmyyyy(r.get("paid_at")), "number": r["number"], "kind": payreq.KINDS[r["kind"]] + (f" {payreq._pct(r)}%" if r.get("pct") else ""),
                         "bank_ref": r.get("payment_ref") or "", "amount": r["amount"]} for r in paid],
           "paid": done, "balance": _r2(max(0.0, total - done)), "seal": po_docs.company_seal()}   # pt.552 — owner: always stamped
    return build_statement_pdf(ctx), ctx


@router.get("/purchase-orders/{po_id}/payment-statement.pdf")
async def statement_pdf(po_id: str, request: Request):
    from routes.procurement import _ctx, _get_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    pdf, _ = await _statement(po, settings, actor)
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="Payment-statement-{po["number"]}.pdf"'})


class StatementIn(BaseModel):
    email: Optional[str] = None
    phone: Optional[str] = None


def _statement_mail(po: dict, ctx: dict, settings: dict) -> str:
    co = _html.escape(settings.get("company_name") or "Nishka Jewellery LLC")
    sup = po.get("supplier") or {}
    bal = f"Balance still due: <b>{alerts._money(ctx['balance'], po.get('currency'))}</b>." if ctx["balance"] > 0.009 else "The PO is now <b>fully paid</b>."
    return f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:560px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:#D83A5D;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">{co} · Payment statement</div>
    <div style="padding:20px;font-size:14px">
      <p style="margin:0 0 10px">Dear {_html.escape(sup.get('contact_person') or sup.get('name') or 'Supplier')},</p>
      <p style="margin:0 0 10px">Please find attached the payment statement for our Purchase Order <b>{_html.escape(po['number'])}</b> (PO value {alerts._money(ctx['po']['total'], po.get('currency'))}):
         {len(ctx['payments'])} payment{'s' if len(ctx['payments']) != 1 else ''} made, total <b>{alerts._money(ctx['paid'], po.get('currency'))}</b>. {bal}</p>
      <p style="margin:0 0 10px;font-size:13px">For any question, simply reply to this e-mail quoting {_html.escape(po['number'])}.</p>
      <p style="margin:14px 0 0;font-size:13px">Regards,<br/>{_html.escape(ctx.get('prepared_by') or 'Procurement')}<br/>{co}</p>
    </div></div></body></html>"""


async def deliver_statement(po: dict, settings: dict, actor: dict, to: str, phone: Optional[str], source: str = "manual") -> dict:
    """E-mail the statement PDF (+ WhatsApp note when a phone is given) and record it on the PO. pt.519 — also used by the 'statement' e-mail reply."""
    from routes.email_service import send_email_with_attachments
    from routes.procurement import _audit, _hist, _now, _who
    from routes.procurement_po_docs import _nexus_send
    pdf, ctx = await _statement(po, settings, actor)
    rec = {"at": _now(), "by": _who(actor), "to": to, "phone": phone or None, "paid": ctx["paid"], "balance": ctx["balance"], "payments": len(ctx["payments"]), "source": source}
    if await payreq._is_test(po):
        rec["email"] = "skipped (QA PO)"
    else:
        try:
            r = await send_email_with_attachments([to], f"Payment statement — Purchase Order {po['number']} — {settings.get('company_name') or 'Nishka Jewellery LLC'}",
                                                  _statement_mail(po, ctx, settings), [(f"Payment-statement-{po['number']}.pdf", pdf, "application/pdf")])
        except Exception as e:  # noqa: BLE001
            r = {"success": False, "error": str(e)}
        rec["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
        if rec["email"].startswith("failed"):
            raise HTTPException(status_code=502, detail=f"The e-mail to {to} could not be sent — {rec['email'][8:]}")
    if phone:
        co = settings.get("company_name") or "Nishka Jewellery LLC"
        name = (po.get("supplier") or {}).get("contact_person") or (po.get("supplier") or {}).get("name") or "Supplier"
        text = (f"Dear {name}, the payment statement for our Purchase Order *{po['number']}* has been sent to your e-mail {to}: {alerts._money(ctx['paid'], po.get('currency'))} paid, "
                + (f"balance {alerts._money(ctx['balance'], po.get('currency'))}." if ctx["balance"] > 0.009 else "the PO is fully paid.") + f" Regards, {actor.get('name') or 'Procurement'} · {co}")
        rec["whatsapp"] = await _nexus_send(po, phone, text)
    else:
        rec["whatsapp"] = "not sent (asked by e-mail)" if source == "email_reply" else "no number on record"
    how = " (supplier replied 'statement')" if source == "email_reply" else ""
    note = f"Payment statement{how} ({len(ctx['payments'])} payment(s), paid {alerts._money(ctx['paid'], po.get('currency'))}, balance {alerts._money(ctx['balance'], po.get('currency'))}) → {to}: e-mail {rec['email']} · WhatsApp {rec['whatsapp']}"
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"payment_statements": rec, "history": _hist(actor, "payment_statement_sent", note)}, "$set": {"updated_at": _now()}})
    await _audit(actor, "payment_statement_sent", "purchase_order", po["po_id"], po["number"], note, po.get("branch", ""))
    return rec


async def supplier_addresses(po: dict) -> list:
    """Every e-mail we hold for this PO's supplier (supplier record, PO snapshot, addresses the PO was mailed to)."""
    sup = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "email": 1}) or {}
    raw = [sup.get("email"), (po.get("supplier") or {}).get("email")] + [m.get("to") for m in po.get("supplier_emails") or []]
    return sorted({a.strip().lower() for x in raw if x for a in re.split(r"[,;\s]+", str(x)) if "@" in a})


@router.post("/purchase-orders/{po_id}/payment-statement/send")
async def send_statement(po_id: str, body: StatementIn, request: Request):
    """E-mail the statement PDF to the supplier + a WhatsApp note from the company number ("sent to your e-mail", no links). Recorded on the PO."""
    from routes.procurement import _ctx, _get_po, can_manage_po, get_po
    from routes.procurement_grnproof import _digits_phone
    from routes.procurement_po_docs import _supplier_phone
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not (await can_manage_po(po, actor, caps) or caps["procurement"] or caps["admin"] or payreq.can_pay(actor, caps, settings)):
        raise HTTPException(status_code=403, detail="Only the person who raised this PO, procurement, Accounts or an admin can send the payment statement")
    if not await db.proc_payment_requests.find_one({"po_id": po_id, "status": "paid"}, {"_id": 1}):
        raise HTTPException(status_code=400, detail="No payment has been made on this PO yet — nothing to put on the statement")
    sup = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "phone": 1, "whatsapp": 1, "email": 1}) or {}
    mails = po.get("supplier_emails") or []
    from routes.procurement_po_docs import split_emails, supplier_to
    to = ", ".join(split_emails(body.email) or await supplier_to(po))   # pt.568 — supplier card first, several addresses allowed
    if not to or "@" not in to:
        raise HTTPException(status_code=400, detail="Add the supplier's e-mail (on the supplier or in the box) — the statement goes by e-mail")
    phone = _digits_phone(body.phone or "") if (body.phone or "").strip() else _supplier_phone(po, sup)
    rec = await deliver_statement(po, settings, actor, to, phone)
    return {"ok": True, "record": rec, "message": f"Statement e-mailed to {to} ({rec['email']}) · WhatsApp {rec['whatsapp']}", "po": await get_po(po_id, request)}
