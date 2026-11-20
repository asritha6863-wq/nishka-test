"""pt.518 — Supplier payment statement for one purchase order (A4): company header + logo, pink band, supplier / PO blocks,
every payment made (date · reference · type · bank ref · amount), totals (PO value · paid · balance left).
pt.552 — the round company seal is stamped over the sign-off box (bottom right), as on the PO."""
from io import BytesIO
from typing import List

from reportlab.lib.pagesizes import A4
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from helpers.po_pdf import CONTENT_W, GREY, GREY_SOFT, LINE, MARGIN, PINK, _Sealed, _band, _body, _bold, _bold_r, _body_r, _company, _esc, _logo_cell, _money, _small, currency_mark


def build_statement_pdf(ctx: dict) -> bytes:
    """ctx: print_date, company{name, address_lines[], phone, trn}, logo, supplier{name, contact_person, email, trn}, po{number, date, currency, payment_terms, total},
    payments[{date, number, kind, bank_ref, amount}], paid, balance, prepared_by, seal (PNG bytes → stamped sign-off box)."""
    buf = BytesIO()
    co, sup, po = ctx["company"], ctx["supplier"], ctx["po"]
    cur = currency_mark(po.get("currency") or "AED", 10)
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=26, bottomMargin=24,
                            title=f"Payment statement {po['number']}", author=co.get("name") or "Nishka Jewellery LLC")
    el: List = []
    left = [Paragraph(f"<b>DATE:</b> {_esc(ctx.get('print_date'))}", _body), Spacer(1, 4), Paragraph(_esc(co.get("name")), _company)]
    left += [Paragraph(_esc(ln), _body) for ln in co.get("address_lines") or []]
    if co.get("trn"):
        left.append(Paragraph(f"TRN: {_esc(co['trn'])}", _body))
    if co.get("trade_licence"):   # pt.553
        left.append(Paragraph(f"Trade licence no.: {_esc(co['trade_licence'])}", _body))
    head = Table([[left, _logo_cell(ctx)]], colWidths=[CONTENT_W - 150, 150])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")] + [(k, (0, 0), (-1, -1), 0) for k in ("LEFTPADDING", "RIGHTPADDING", "TOPPADDING", "BOTTOMPADDING")]))
    band = Table([[Paragraph("PAYMENT STATEMENT", _band)]], colWidths=[CONTENT_W], rowHeights=[22])
    band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PINK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    el += [head, Spacer(1, 10), band, Spacer(1, 8)]
    half = CONTENT_W / 2
    sup_cell = [Paragraph("<b>Supplier</b>", _bold), Paragraph(_esc(sup.get("name")), _body)]
    for k, lbl in (("contact_person", "Attn"), ("email", "E-mail"), ("trn", "TRN")):
        if sup.get(k):
            sup_cell.append(Paragraph(f"{lbl}: {_esc(sup[k])}", _small))
    po_cell = [Paragraph("<b>Purchase order</b>", _bold), Paragraph(f"{_esc(po['number'])} · dated {_esc(po.get('date'))}", _body),
               Paragraph(f"PO value (incl. VAT): {cur} {_money(po.get('total'))}", _body)]
    if po.get("payment_terms"):
        po_cell.append(Paragraph(f"Payment terms: {_esc(po['payment_terms'])}", _small))
    blocks = Table([[sup_cell, po_cell]], colWidths=[half, half])
    blocks.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), 0.6, LINE), ("LINEAFTER", (0, 0), (0, 0), 0.6, LINE),
                                ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    el += [blocks, Spacer(1, 12)]
    widths = [70, 110, 120, CONTENT_W - 70 - 110 - 120 - 95, 95]
    rows = [[Paragraph(f"<b>{h}</b>", _bold_r if i == 4 else _bold) for i, h in enumerate(("Date", "Payment no.", "Type", "Bank reference", f"Amount ({cur})"))]]
    for p in ctx["payments"]:
        rows.append([Paragraph(_esc(p["date"]), _body), Paragraph(_esc(p["number"]), _body), Paragraph(_esc(p["kind"]), _body), Paragraph(_esc(p["bank_ref"]), _body),
                     Paragraph(_money(p["amount"]), _body_r)])
    if len(rows) == 1:
        rows.append([Paragraph("No payment made yet.", _body), "", "", "", ""])
    tot = [("Total paid", ctx["paid"]), ("Balance left", ctx["balance"])]
    for lbl, v in tot:
        rows.append(["", "", "", Paragraph(f"<b>{lbl}</b>", _bold_r), Paragraph(f"<b>{_money(v)}</b>", _bold_r)])
    t = Table(rows, colWidths=widths, repeatRows=1)
    n = len(rows)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), GREY), ("GRID", (0, 0), (-1, n - 3), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("BACKGROUND", (3, n - 2), (-1, n - 1), GREY_SOFT), ("BOX", (3, n - 2), (-1, n - 1), 0.5, LINE), ("LINEABOVE", (3, n - 1), (-1, n - 1), 0.5, LINE),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    el += [t, Spacer(1, 14)]
    note = "This PO is fully paid." if float(ctx["balance"] or 0) <= 0.009 else f"Balance still due on this PO: {cur} {_money(ctx['balance'])}."
    el += [Paragraph(note, _bold), Spacer(1, 6),
           Paragraph(f"For any question about these payments, reply to the e-mail quoting {_esc(po['number'])}.", _small), Spacer(1, 18)]
    prep = Paragraph(f"Prepared by {_esc(ctx.get('prepared_by') or 'Procurement')} · {_esc(co.get('name'))}", _small)
    if ctx.get("seal"):
        box = Table([[prep, [Paragraph(f"<b>For {_esc(co.get('name'))}</b>", _bold), Spacer(1, 60), Paragraph("Company seal", _small)]]], colWidths=[CONTENT_W - 190, 190])
        box.setStyle(TableStyle([("VALIGN", (0, 0), (0, 0), "BOTTOM"), ("VALIGN", (1, 0), (1, 0), "TOP"), ("BOX", (1, 0), (1, 0), 0.6, LINE),
                                 ("LEFTPADDING", (0, 0), (0, 0), 0), ("LEFTPADDING", (1, 0), (1, 0), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        el.append(KeepTogether([_Sealed(box, ctx["seal"])]))
    else:
        el.append(prep)
    doc.build(el)
    return buf.getvalue()

