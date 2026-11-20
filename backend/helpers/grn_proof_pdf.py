"""pt.436 — Signed delivery note: an A4 "Goods received" sheet with the PO / GRN facts, the received lines, the photographed
delivery note (if one was scanned) and a red RECEIVED stamp carrying the receiver's handwritten signature.
pt.552 — the round company seal is stamped beside the RECEIVED stamp (always)."""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from helpers.po_pdf import _Sealed

INK = colors.HexColor("#1F2937")
MUTED = colors.HexColor("#6B7280")
LINE = colors.HexColor("#E5E7EB")
RED = colors.HexColor("#B91C1C")
ROSE = colors.HexColor("#D83A5D")

H = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=INK)
EYE = ParagraphStyle("eye", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=ROSE)
P = ParagraphStyle("p", fontName="Helvetica", fontSize=9, leading=12, textColor=INK)
SM = ParagraphStyle("sm", fontName="Helvetica", fontSize=7.5, leading=9.5, textColor=MUTED)
TH = ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=7.5, leading=9.5, textColor=MUTED)
STAMP = ParagraphStyle("stamp", fontName="Helvetica-Bold", fontSize=20, leading=23, textColor=RED, alignment=TA_CENTER)
STAMP_SM = ParagraphStyle("stamp_sm", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=RED, alignment=TA_CENTER)


def _esc(s) -> str:
    return str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _q(v) -> str:
    try:
        f = float(v or 0)
    except (TypeError, ValueError):
        return "0"
    return f"{f:g}"


def _fit(data: bytes, max_w: float, max_h: float):
    """Image flowable scaled to fit the box, keeping the aspect ratio."""
    reader = ImageReader(BytesIO(data))
    iw, ih = reader.getSize()
    if not iw or not ih:
        return None
    k = min(max_w / iw, max_h / ih)
    return Image(BytesIO(data), width=iw * k, height=ih * k)


def _stamp(ctx: dict, width: float):
    """Red bordered RECEIVED stamp: store · GRN · date · signature · receiver."""
    sig = ctx.get("signature_png")
    sig_img = _fit(sig, 58 * mm, 20 * mm) if sig else Paragraph("—", STAMP_SM)
    inner = Table([
        [Paragraph("RECEIVED", STAMP)],
        [Paragraph(f"{_esc(ctx.get('company_name') or 'Nishka Jewellery LLC')} · {_esc(ctx.get('branch'))}", STAMP_SM)],
        [Paragraph(f"{_esc(ctx.get('grn_number'))} · {_esc(ctx.get('received_on'))}", STAMP_SM)],
        [sig_img],
        [Paragraph(f"{_esc(ctx.get('signer_name'))}" + (f" ({_esc(ctx['signer_id'])})" if ctx.get("signer_id") else ""), STAMP_SM)],
        [Paragraph(f"signed {_esc(ctx.get('signed_at'))}", ParagraphStyle("x", parent=STAMP_SM, fontName="Helvetica", fontSize=7))],
    ], colWidths=[width])
    inner.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1.6, RED), ("INNERGRID", (0, 0), (-1, -1), 0, colors.white),
        ("LINEBELOW", (0, 0), (0, 0), 0.8, RED), ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return inner


def build_grn_proof_pdf(ctx: dict) -> bytes:
    """ctx: company_name, company_address, branch, po_number, grn_number, supplier_name, supplier_address, delivery_note_no, received_on,
    received_by, signer_name, signer_id, signed_at, signature_png (bytes|None), notes, lines [{description, model, unit, ordered_qty, received_qty, rejected_qty, remarks}],
    note_images [bytes] (photographed / rendered delivery-note pages), short_lines [str], seal (PNG bytes | None)."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=f"Goods received {ctx.get('grn_number', '')}", author=ctx.get("company_name") or "Nishka Jewellery LLC")
    W = A4[0] - 28 * mm
    story = []
    head_left = [Paragraph("GOODS RECEIVED · SIGNED DELIVERY NOTE", EYE), Paragraph(f"{_esc(ctx.get('grn_number'))} against {_esc(ctx.get('po_number'))}", H),
                 Paragraph(f"{_esc(ctx.get('company_name') or 'Nishka Jewellery LLC')}" + (f" · {_esc(ctx['company_address'])}" if ctx.get("company_address") else "")
                           + (f" · TRN {_esc(ctx['company_trn'])}" if ctx.get("company_trn") else "") + (f" · Trade licence no. {_esc(ctx['company_trade_licence'])}" if ctx.get("company_trade_licence") else ""), SM)]
    facts = Table([
        [Paragraph("Supplier", TH), Paragraph(_esc(ctx.get("supplier_name")) + (f"<br/><font color='#6B7280'>{_esc(ctx['supplier_address'])}</font>" if ctx.get("supplier_address") else ""), P)],
        [Paragraph("Delivered to", TH), Paragraph(_esc(ctx.get("branch")), P)],
        [Paragraph("Delivery note", TH), Paragraph(_esc(ctx.get("delivery_note_no") or "—"), P)],
        [Paragraph("Received on", TH), Paragraph(_esc(ctx.get("received_on")), P)],
        [Paragraph("Received by", TH), Paragraph(_esc(ctx.get("received_by")), P)],
    ], colWidths=[26 * mm, W * 0.5 - 26 * mm])
    facts.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    top = Table([[head_left, facts]], colWidths=[W * 0.5, W * 0.5])
    top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story += [top, Spacer(1, 5 * mm)]

    rows = [[Paragraph(h, TH) for h in ("#", "Item", "Ordered", "Received now", "Rejected", "Remarks")]]
    for i, ln in enumerate(ctx.get("lines") or [], 1):
        item = _esc(ln.get("description")) + (f"<br/><font color='#6B7280' size='7'>{_esc(ln.get('model'))}</font>" if ln.get("model") else "")
        rows.append([Paragraph(str(i), P), Paragraph(item, P), Paragraph(f"{_q(ln.get('ordered_qty'))} {_esc(ln.get('unit') or '')}", P),
                     Paragraph(f"<b>{_q(ln.get('received_qty'))}</b> {_esc(ln.get('unit') or '')}", P), Paragraph(_q(ln.get("rejected_qty")), P), Paragraph(_esc(ln.get("remarks") or ""), SM)])
    tbl = Table(rows, colWidths=[8 * mm, W - 8 * mm - 22 * mm - 26 * mm - 18 * mm - 40 * mm, 22 * mm, 26 * mm, 18 * mm, 40 * mm], repeatRows=1)
    tbl.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, ROSE), ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    story.append(tbl)
    if ctx.get("short_lines"):
        story += [Spacer(1, 2 * mm), Paragraph("Short / not delivered: " + "; ".join(_esc(s) for s in ctx["short_lines"]), SM)]
    if ctx.get("notes"):
        story += [Spacer(1, 2 * mm), Paragraph(f"Notes: {_esc(ctx['notes'])}", SM)]
    story.append(Spacer(1, 6 * mm))

    stamp = _stamp(ctx, 72 * mm)
    legal = Paragraph("The goods listed above were received at the store named, in the quantities shown, on the date shown. Quantities marked rejected were refused at the door. "
                      "This stamped sheet is the buyer's acknowledgement of delivery to the supplier; it is not an acceptance of the invoice.", SM)
    foot = Table([[legal, stamp]], colWidths=[W - 72 * mm - 6 * mm, 72 * mm + 6 * mm])
    foot.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (0, 0), 6 * mm)]))
    story.append(KeepTogether([_Sealed(foot, ctx["seal"], right=84 * mm) if ctx.get("seal") else foot]))   # pt.552 — company seal beside the RECEIVED stamp

    for n, img in enumerate(ctx.get("note_images") or [], 1):
        pic = _fit(img, W, A4[1] - 24 * mm - 14 * mm - 80 * mm)  # leave room for the heading and the stamp on the same page
        if not pic:
            continue
        story += [PageBreak(), Paragraph(f"Supplier delivery note · page {n}" + (f" · {_esc(ctx.get('delivery_note_no'))}" if ctx.get("delivery_note_no") else ""), EYE), Spacer(1, 2 * mm), pic, Spacer(1, 3 * mm), _stamp(ctx, 72 * mm)]
    doc.build(story)
    return buf.getvalue()
