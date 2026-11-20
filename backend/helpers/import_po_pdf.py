"""pt.553 — Jewellery IMPORT purchase order (supplier outside the UAE + Diamond Ornaments): landscape A4, 2 pages, after the owner's
PO-IMP-2026-0147 sample, in the normal PO's colours (pink band, grey section headers, Nishka logo). Page 1 — header (company · address · TRN |
PO number · PO date · dispatch by | logo), pink 'PURCHASE ORDER — Import of … Jewellery — India to UAE' band, Buyer / importer of record · Supplier / exporter · Shipping & payment, order details (metal · purity · pcs · gross ·
stone · net · pure wt · line value · HS code + totals), notes, total PO value + basis. Page 2 — supplier bank details (+ intermediary banks),
documents required, packing & marking, key terms, the usual Nishka signature boxes (seal stamped) + the supplier's acceptance box."""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from helpers.po_pdf import GREY, GREY_SOFT, LINE, PINK, _Sealed, _esc, _logo_cell, _money, _pcs, _sig_image

BAND, LABEL, RULE, INK = GREY, GREY_SOFT, LINE, colors.black   # pt.553b — same colour code as the normal PO
PAGE_W, PAGE_H = landscape(A4)
M = 28
W = PAGE_W - 2 * M

_b = ParagraphStyle("b", fontName="Helvetica", fontSize=7.6, leading=9.4, textColor=INK)
_bb = ParagraphStyle("bb", parent=_b, fontName="Helvetica-Bold")
_bc = ParagraphStyle("bc", parent=_b, alignment=1)
_bbc = ParagraphStyle("bbc", parent=_bb, alignment=1)
_br = ParagraphStyle("br", parent=_b, alignment=2)
_bbr = ParagraphStyle("bbr", parent=_bb, alignment=2)
_band = ParagraphStyle("band", parent=_bb, fontSize=8.6, leading=10.5)
_title = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=12, leading=15, alignment=1, textColor=colors.white)
_co = ParagraphStyle("co", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=INK)
_meta = ParagraphStyle("meta", parent=_b, fontSize=8.6, leading=11)
_bs = ParagraphStyle("bs", parent=_b, fontSize=7.0, leading=8.4)   # page 2 when the sign-off would spill onto a 3rd page


def _wt(v) -> str:
    try:
        return f"{float(v):,.3f}" if v not in (None, "") else ""
    except (TypeError, ValueError):
        return str(v)


def _band_row(text: str) -> Table:
    t = Table([[Paragraph(_esc(text), _band)]], colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BAND), ("BOX", (0, 0), (-1, -1), 0.6, RULE), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def _kv_box(title: str, rows: list, width: float) -> Table:
    data = [[Paragraph(_esc(title), _band), ""]] + [[Paragraph(_esc(k), _bb), Paragraph(v if str(v).startswith("<b>") else _esc(v), _b)] for k, v in rows if v not in (None, "")]
    t = Table(data, colWidths=[width * 0.32, width * 0.68])
    t.setStyle(TableStyle([("SPAN", (0, 0), (1, 0)), ("BACKGROUND", (0, 0), (-1, 0), BAND), ("BACKGROUND", (0, 1), (0, -1), LABEL),
                           ("GRID", (0, 0), (-1, -1), 0.6, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2)]))
    return t


def _numbered(items: list, style=_b) -> list:
    out = []
    for i, txt in enumerate(items or [], 1):
        head, sep, rest = str(txt).partition(":")
        body = f"<b>{_esc(head)}:</b>{_esc(rest)}" if sep and len(head) <= 60 else _esc(txt)
        out.append(Paragraph(f"{i}. {body}", ParagraphStyle("n", parent=style, leftIndent=10, firstLineIndent=-10)))
    return out


def _page1(ctx: dict) -> list:
    co, po, imp, sup, cur = ctx["company"], ctx["po"], ctx["import"], ctx["supplier"], ctx["po"]["currency"]
    b = ctx["buyer"]
    BW = (W - 12) / 3   # three boxes edge to edge with the pink band
    left = [Paragraph(_esc(co["name"]), _co), Paragraph(_esc(b.get("address")), _meta), Paragraph(f"<b>TRN:</b> {_esc(co.get('trn'))}", _meta)]
    meta_rows = [("PO number", f"<b>{_esc(po['number'])}</b>"), ("PO date", _esc(po["date"])), ("Dispatch by", _esc(imp.get("dispatch_by") or "—"))]   # currency / credit sit in Shipping & payment
    meta = Table([[Paragraph(f"<b>{k}:</b>", _meta), Paragraph(v, _meta)] for k, v in meta_rows], colWidths=[104, 116])
    meta.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 0.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.6), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    head = Table([[left, meta, _logo_cell(ctx)]], colWidths=[W - 380, 230, 150])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (2, 0), (2, 0), "RIGHT"), ("LEFTPADDING", (0, 0), (0, 0), 0), ("RIGHTPADDING", (-1, 0), (-1, 0), 0),
                              ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    band = Table([[Paragraph(f"PURCHASE ORDER — {_esc(imp['subtitle'])}", _title)]], colWidths=[W], rowHeights=[22])
    band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PINK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    buyer = _kv_box("BUYER / IMPORTER OF RECORD", [("Company", f"<b>{_esc(co['name']).upper()}</b>"), ("Address", b.get("address")),
                                                   ("Trade Licence No.", b.get("trade_licence")), ("Import Code", b.get("import_code")), ("VAT TRN", co.get("trn")),
                                                   ("Contact Person", b.get("contact")), ("Contact No.", b.get("phone")), ("Email", b.get("email"))], BW)
    bank = ", ".join(x for x in [sup.get("bank_name"), f"A/c {sup['bank_account']}" if sup.get("bank_account") else "", f"SWIFT {sup['bank_swift']}" if sup.get("bank_swift") else ""] if x)
    seller = _kv_box("SUPPLIER / EXPORTER", [("Company", f"<b>{_esc(sup['name']).upper()}</b>"), ("Address", ", ".join(sup.get("address_lines") or [])), ("IEC Code", sup.get("iec_code")),
                                             ("PAN", sup.get("pan")), (sup.get("tax_label") or "GSTIN", sup.get("trn")), ("GJEPC No.", sup.get("rcmc")), ("Bank", bank),
                                             ("Contact Person", sup.get("contact_person")), ("Contact No.", ", ".join(sup.get("phones") or [])), ("Email", sup.get("email"))], BW)
    ship = _kv_box("SHIPPING & PAYMENT", [("Incoterms 2020", imp.get("incoterms")), ("Import clearance", imp.get("clearance")), ("Origin", imp.get("origin")), ("Carrier", imp.get("carrier")),
                                          ("Insurance", imp.get("insurance")), ("Currency", cur), ("Gold rate", imp.get("gold_rate")), ("Payment", imp.get("payment")), ("Duty", imp.get("duty"))], BW)
    blocks = Table([[buyer, seller, ship]], colWidths=[BW + 6, BW + 6, BW])
    blocks.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (1, 0), 6), ("RIGHTPADDING", (2, 0), (2, 0), 0)]))

    cols = [("#", 18), ("Description", None), ("Metal", 62), ("Purity", 54), ("Qty (pcs)", 46), ("Gross wt (g)", 62), ("Stone wt (g)", 58), ("Net wt (g)", 58), ("Pure wt (g)", 58),
            (f"Line total value ({cur})", 92), ("HS code", 50)]
    fixed = sum(w for _, w in cols if w)
    widths = [w or (W - fixed) for _, w in cols]
    rows = [[Paragraph(f"<b>{_esc(h)}</b>", _bbc) for h, _ in cols]]
    for i, ln in enumerate(ctx["lines"], 1):
        desc = _esc(ln["item"]) + (f"<br/><font size=6.5 color='#8A6A12'>{_esc(ln['ornament'])}</font>" if ln.get("ornament") and ln["ornament"].upper() != str(ln["item"]).upper() else "")
        rows.append([Paragraph(str(i), _bc), Paragraph(desc, _b), Paragraph(_esc(ln.get("metal") or "—"), _bc), Paragraph(_esc(ln.get("purity") or "—"), _bc),
                     Paragraph(_pcs(ln.get("qty")), _bc), Paragraph(_wt(ln.get("gross_weight")), _bc), Paragraph(_wt(ln.get("stone_weight")), _bc),
                     Paragraph(_wt(ln.get("net_weight")), _bc), Paragraph(_wt(ln.get("pure_weight")), _bc), Paragraph(f"<b>{_money(ln.get('amount'))}</b>", _bc),
                     Paragraph(_esc(ln.get("hs_code") or ""), _bc)])
    t = ctx["totals"]
    rows.append([Paragraph("<b>TOTAL</b>", _bbr), "", "", "", Paragraph(f"<b>{_pcs(t['qty'])}</b>", _bc), Paragraph(f"<b>{_wt(t['gross'])}</b>", _bc),
                 Paragraph(f"<b>{_wt(t['stone'])}</b>", _bc), Paragraph(f"<b>{_wt(t['net'])}</b>", _bc), Paragraph(f"<b>{_wt(t['pure'])}</b>", _bc),
                 Paragraph(f"<b>{_money(ctx.get('subtotal'))}</b>", _bc), ""])
    order = Table(rows, colWidths=widths, repeatRows=1)
    order.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), BAND), ("BACKGROUND", (0, -1), (-1, -1), BAND), ("GRID", (0, 0), (-1, -1), 0.6, RULE),
                               ("SPAN", (0, -1), (3, -1)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]))
    ps = ctx.get("pure_summary") or []   # pt.560 — pure weight by jewellery group
    pure = [Spacer(1, 4), Paragraph("<b>Pure weight:</b> " + " &nbsp;·&nbsp; ".join(f"<b>{_esc(x['label'])}{' ' + _esc(x['purity']) if x.get('purity') else ''}</b>: {_wt(x['pure_weight'])} g pure" for x in ps)
                                    + f" &nbsp;·&nbsp; <b>Total: {_wt(t['pure'])} g pure</b>", _b)] if ps else []
    notes = [Paragraph(f"<b>{_esc(h)}:</b>{_esc(r)}" if s else _esc(n), _b) for n in imp.get("notes") or [] for h, s, r in [str(n).partition(":")]]
    vat = ctx.get("vat") or 0
    tot_rows = [[Paragraph("<b>TOTAL PO VALUE</b>", _bb), Paragraph(f"<b>{_esc(cur)} {_money(ctx.get('total'))}</b>", ParagraphStyle("tv", parent=_bb, fontSize=10, leading=12))]]
    if vat:
        tot_rows.insert(0, [Paragraph(f"VAT {ctx.get('vat_pct') or 0:g}%", _b), Paragraph(f"{_esc(cur)} {_money(vat)}", _b)])
    if imp.get("basis"):
        tot_rows.append([Paragraph("<b>Basis of final value</b>", _bb), Paragraph(_esc(imp["basis"]), _b)])
    tot = Table(tot_rows, colWidths=[92, 196])
    tot.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.6, RULE), ("BACKGROUND", (0, 0), (0, -1), LABEL), ("BACKGROUND", (0, -1 if not imp.get("basis") else -2), (-1, -1 if not imp.get("basis") else -2), BAND),
                             ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    foot = Table([[notes, tot]], colWidths=[W - 300, 300])
    foot.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0), ("RIGHTPADDING", (0, 0), (0, 0), 12), ("LEFTPADDING", (1, 0), (1, 0), 12)]))
    return [head, Spacer(1, 8), band, Spacer(1, 6), blocks, Spacer(1, 8), _band_row("ORDER DETAILS"), order, *pure, Spacer(1, 6), foot]


def _bank_table(ctx: dict) -> list:
    sup, cur = ctx["supplier"], ctx["po"]["currency"]
    if not (sup.get("bank_account") or sup.get("bank_name")):
        return []
    hdr = ["Beneficiary", "Beneficiary A/c no.", "Beneficiary bank", "SWIFT", "Intermediary bank (option)", "Intermediary SWIFT", "Routing no.", f"{sup.get('bank_name') or 'Bank'} a/c with intermediary"]
    inter = [x for x in sup.get("bank_intermediaries") or [] if any(str(x.get(k) or "").strip() for k in ("bank", "swift", "routing", "account"))] or [{}]
    rows = [[Paragraph(f"<b>{_esc(h)}</b>", _bbc) for h in hdr]]
    for i, x in enumerate(inter):
        label = (f"Option {i + 1}: " if len(inter) > 1 else "") + str(x.get("bank") or "")
        first = [Paragraph(f"<b>{_esc(sup.get('bank_beneficiary') or sup['name'])}</b>", _bc), Paragraph(f"<b>{_esc(sup.get('bank_account'))}</b>", _bc),
                 Paragraph(_esc(sup.get("bank_name")), _bc), Paragraph(_esc(sup.get("bank_swift")), _bc)] if i == 0 else ["", "", "", ""]
        rows.append(first + [Paragraph(_esc(label), _bc), Paragraph(_esc(x.get("swift")), _bc), Paragraph(_esc(x.get("routing")), _bc), Paragraph(_esc(x.get("account")), _bc)])
    t = Table(rows, colWidths=[W * f for f in (0.13, 0.11, 0.1, 0.075, 0.2, 0.1, 0.08, 0.205)])
    st = [("BACKGROUND", (0, 0), (-1, 0), LABEL), ("GRID", (0, 0), (-1, -1), 0.6, RULE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
    if len(inter) > 1:
        st += [("SPAN", (c, 1), (c, len(inter))) for c in range(4)]
    t.setStyle(TableStyle(st))
    return [_band_row(f"SUPPLIER BANK DETAILS — {cur} remittance (as per supplier's signed letter)"), t, Spacer(1, 7)]


def _signoff(ctx: dict) -> Table:
    co, sup = ctx["company"], ctx["supplier"]
    signers = list(ctx.get("signers") or [])[:4]
    while len(signers) < 3:
        signers.append({"label": "", "name": ""})
    n, nish_w = len(signers), W * 0.62
    cw = nish_w / n
    nish = Table([[Paragraph(f"<b>FOR {_esc(co['name']).upper()}</b>", _bbc)] + [""] * (n - 1),
                  [Paragraph(f"<b>{_esc(s.get('label'))}</b>", _bc) for s in signers],
                  [_sig_image(s.get("image"), max_w=cw - 16, max_h=40) for s in signers],
                  [Paragraph(_esc(s.get("name") or ""), _bc) for s in signers],
                  [Paragraph(f"Date: {_esc(ctx['po']['date'])}", _b)] + [""] * (n - 1)], colWidths=[cw] * n, rowHeights=[16, 14, 46, 16, 14])
    nish.setStyle(TableStyle([("SPAN", (0, 0), (-1, 0)), ("SPAN", (0, -1), (-1, -1)), ("GRID", (0, 0), (-1, -1), 0.6, RULE), ("BACKGROUND", (0, 0), (-1, 1), BAND), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                              ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    nish_flow = _Sealed(nish, ctx["seal"], right=52) if ctx.get("seal") else nish
    a = ctx.get("acceptance") or {}   # pt.561 — no designation; filled once the supplier confirmed by the e-mail link / reply
    acc = Table([[Paragraph(f"<b>FOR {_esc(sup['name']).upper()} (ACCEPTANCE)</b>", _bbc)], [Paragraph(f"Name: {_esc(a.get('name') or '')}", _b)],
                 [Paragraph(f"<b>Confirmed online</b> ({_esc(a.get('via'))})" if a else "Signature &amp; company stamp:", _b)], [Paragraph(f"Date: {_esc(a.get('date') or '')}", _b)],
                 [Paragraph("Or accept with the Confirm link in our e-mail, or reply to it.", _b)]],
                colWidths=[W - nish_w - 10], rowHeights=[16, 16, 46, 16, 24])
    acc.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.6, RULE), ("BACKGROUND", (0, 0), (-1, 0), BAND), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    out = Table([[nish_flow, acc]], colWidths=[nish_w + 10, W - nish_w - 10])
    out.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (0, 0), 10), ("RIGHTPADDING", (1, 0), (1, 0), 0)]))
    return out


def _page2(ctx: dict, style=_b) -> list:
    imp = ctx["import"]
    docs = _numbered(imp.get("documents"), style)
    half = (len(docs) + 1) // 2
    docs_t = Table([[docs[:half], docs[half:]]], colWidths=[W / 2, W / 2])
    docs_t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4)]))
    el = _bank_table(ctx)
    if docs:
        el += [_band_row("DOCUMENTS REQUIRED — send scans for pre-check before dispatch; originals with shipment"), docs_t, Spacer(1, 6)]
    if imp.get("packing"):
        el += [_band_row("PACKING & MARKING"), Spacer(1, 2), *_numbered(imp["packing"], style), Spacer(1, 6)]
    if imp.get("terms"):
        el += [_band_row("KEY TERMS & CONDITIONS"), Spacer(1, 2), *_numbered(imp["terms"], style), Spacer(1, 8)]
    if imp.get("closing"):
        el.append(Paragraph(_esc(imp["closing"]), style))
    el += [Spacer(1, 6), KeepTogether([_signoff(ctx)])]
    return el


def build_import_po_pdf(ctx: dict) -> bytes:
    """Normal text first; if the sign-off would spill onto a 3rd page, page 2 is rebuilt in a smaller font."""
    for style in (_b, _bs):
        buf = BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=M, rightMargin=M, topMargin=M, bottomMargin=M,
                                title=f"Purchase Order {ctx['po']['number']}", author=ctx["company"]["name"])
        doc.build(_page1(ctx) + [PageBreak()] + _page2(ctx, style))
        if doc.page <= 2:
            break
    return buf.getvalue()
