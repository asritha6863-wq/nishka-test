"""pt.342 — Nishka purchase-order PDF (A4 portrait) replicating the approved sample:
pink PURCHASE ORDER band, NISHKA / MOMENTOUS JEWELLERY wordmark, Delivery-to / Invoice-to / Supplier blocks,
SI NO · Item · Brand · Price/Unit · Quantity · Amount table, Total / VAT / Total incl. VAT, amount in words,
payment terms, REF # + date, three-box signature strip (with uploaded signature images)."""
import os
from io import BytesIO
from typing import List, Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Flowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PINK = colors.HexColor("#D83A5D")
GREY = colors.HexColor("#D8D8D8")
GREY_SOFT = colors.HexColor("#EFEFEF")
LINE = colors.HexColor("#969696")
BLACK = colors.black
PAGE_W, PAGE_H = A4
MARGIN = 40
CONTENT_W = PAGE_W - 2 * MARGIN  # 515pt

_body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=14, textColor=BLACK)
_body_c = ParagraphStyle("body_c", parent=_body, alignment=TA_CENTER)
_body_r = ParagraphStyle("body_r", parent=_body, alignment=TA_RIGHT)
_bold = ParagraphStyle("bold", parent=_body, fontName="Helvetica-Bold")
_bold_c = ParagraphStyle("bold_c", parent=_bold, alignment=TA_CENTER)
_bold_r = ParagraphStyle("bold_r", parent=_bold, alignment=TA_RIGHT)
_small = ParagraphStyle("small", parent=_body, fontSize=9.5, leading=12.5)
_band = ParagraphStyle("band", parent=_bold, fontSize=12, leading=15, textColor=colors.white, alignment=TA_CENTER)
_company = ParagraphStyle("company", parent=_bold, fontSize=15, leading=19)
_words = ParagraphStyle("words", parent=_body, fontName="Helvetica-Oblique", alignment=TA_CENTER)
_logo = ParagraphStyle("logo", parent=_bold, fontSize=20, leading=24, textColor=colors.HexColor("#D93A5E"), alignment=TA_RIGHT)
_logo_sub = ParagraphStyle("logo_sub", parent=_body, fontSize=6, leading=8, textColor=colors.HexColor("#D93A5E"), alignment=TA_RIGHT)


def _esc(s) -> str:
    return str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _kv(S: dict, label: str, value) -> Paragraph:
    return Paragraph(f"<b>{_esc(label)}:</b> {_esc(value)}", S["body"])


def _money(v) -> str:
    try:
        return f"{float(v or 0):,.2f}"
    except (TypeError, ValueError):
        return "0.00"


def _wt(v) -> str:
    """pt.544 — grams: 2,560 · 48.25 · — when not given."""
    if v in (None, ""):
        return "—"
    try:
        return f"{float(v):,.3f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return "—"


def _pcs(v) -> str:
    """pt.552 — pieces: whole numbers without decimals (2 · 1,250), a fraction keeps its decimals."""
    try:
        f = float(v or 0)
    except (TypeError, ValueError):
        return "0"
    return f"{f:,.0f}" if f.is_integer() else f"{f:,.3f}".rstrip("0").rstrip(".")


def _qty(v) -> str:
    try:
        f = float(v or 0)
    except (TypeError, ValueError):
        return "0.00"
    return f"{f:,.2f}"


_ONES = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _words_int(n: int) -> str:
    if n == 0:
        return "zero"
    parts = []
    for div, name in ((1_000_000_000, "billion"), (1_000_000, "million"), (1_000, "thousand")):
        if n >= div:
            parts.append(_words_int(n // div) + " " + name)
            n %= div
    if n >= 100:
        parts.append(_ONES[n // 100] + " hundred")
        n %= 100
    if n >= 20:
        parts.append(_TENS[n // 10] + ("-" + _ONES[n % 10] if n % 10 else ""))
    elif n:
        parts.append(_ONES[n])
    return " ".join(parts)


_CURRENCY_WORDS = {"AED": ("dirham", "dirhams", "fils", "fils"), "SAR": ("riyal", "riyals", "halala", "halalas"), "INR": ("rupee", "rupees", "paisa", "paise"),
                   "USD": ("dollar", "dollars", "cent", "cents"), "EUR": ("euro", "euros", "cent", "cents"), "GBP": ("pound", "pounds", "penny", "pence")}


def amount_in_words(total: float, currency: str = "AED") -> str:
    """pt.350 — 'Four thousand two hundred dirhams only' · 'One million two hundred thousand dirhams and fifty fils only'
    (thousand / million / billion — never lakhs; no more '00/100')."""
    amt = round(float(total or 0), 2)
    whole = int(amt)
    fils = int(round((amt - whole) * 100))
    if fils == 100:
        whole, fils = whole + 1, 0
    cur = str(currency or "AED").upper()
    one, many, sub_one, sub_many = _CURRENCY_WORDS.get(cur, (cur, cur, "fils", "fils"))
    w = _words_int(whole)
    text = f"{w} {one if whole == 1 else many}"
    if fils:
        text += f" and {_words_int(fils)} {sub_one if fils == 1 else sub_many}"
    text += " only"
    return text[:1].upper() + text[1:]


# pt.351 — the ONE official Dirham glyph (source: static/img/dirham_official.png — never redraw it)
_SYMBOL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "img", "dirham_inline.png")
DIRHAM_ASPECT = 1.153      # glyph width / height (trimmed to the ink)
DIGIT_HEIGHT = 0.76        # pt.488 — a touch taller than Helvetica digits (0.70) so the sign never reads smaller


def currency_mark(currency: str = "AED", font_size: float = 10.5) -> str:
    """The UAE Dirham sign as an inline image: exactly as tall as the digits next to it, sitting on the baseline."""
    if str(currency or "AED").upper() == "AED" and os.path.exists(_SYMBOL_PATH):
        h = round(font_size * DIGIT_HEIGHT, 2)
        return f'<img src="{_SYMBOL_PATH}" width="{round(h * DIRHAM_ASPECT, 2)}" height="{h}" valign="baseline"/>'
    return _esc(currency or "AED")


def _sig_image(data: Optional[bytes], max_w: float = 110, max_h: float = 44, align: str = "CENTER"):
    if not data:
        return ""
    try:
        reader = ImageReader(BytesIO(data))
        iw, ih = reader.getSize()
        scale = min(max_w / iw, max_h / ih, 1.0)
        img = Image(BytesIO(data), width=iw * scale, height=ih * scale)
        img.hAlign = align
        return img
    except Exception:  # noqa: BLE001 — a broken upload must never block the PO
        return ""


class _Sealed(Flowable):
    """pt.552 — the signature strip with the round company seal stamped over its bottom-right corner."""
    SIZE = 84

    def __init__(self, table: Table, seal: bytes, right: float = None):
        super().__init__()
        self.t, self.seal, self.right = table, ImageReader(BytesIO(seal)), right   # right = seal centre's distance from the right edge

    def wrap(self, aw, ah):
        self.w, self.h = self.t.wrap(aw, ah)
        return self.w, self.h

    def draw(self):
        self.t.drawOn(self.canv, 0, 0)
        s = self.SIZE
        self.canv.saveState()
        self.canv.translate(self.w - (self.right if self.right is not None else s / 2 + 8), s / 2 - 10)
        self.canv.rotate(-10)
        self.canv.drawImage(self.seal, -s / 2, -s / 2, s, s, mask="auto")
        self.canv.restoreState()


def _logo_cell(ctx: dict) -> list:
    """pt.343 — top-right of the header: the company logo (Settings upload, else the bundled official Nishka logo)."""
    img = _sig_image(ctx.get("logo"), max_w=150, max_h=68, align="RIGHT")
    if img:
        return [img]
    return [Paragraph("NISHKA", _logo), Spacer(1, 6), Paragraph("MOMENTOUS JEWELLERY", _logo_sub)]


def build_po_pdf(ctx: dict) -> bytes:
    """ctx keys: print_date, company{name, address_lines[], phone, trn}, deliver_to{name, address, phone, trn}, invoice_to{…},
    po{number, date, valid_till, version, credit_days, currency}, supplier{name, address_lines[], contact_person, email, phones[], trn, website},
    lines[{item, model, brand, unit_price, qty, amount}], subtotal, vat_pct, vat, total, words, terms[], ref_no, ref_date,
    signers[{label, name, image(bytes|None)}]
    pt.514/515 — a PO that spills onto page 2 is rebuilt tighter (less spacing, then smaller type, down to 75 %) until it fits one
    page; if it never does, the roomiest version is used and the REF + signature block moves to page 2 as one piece (never split).
    pt.553 — jewellery import POs (ctx['import']) use their own landscape layout."""
    if ctx.get("import"):
        from helpers.import_po_pdf import build_import_po_pdf
        return build_import_po_pdf(ctx)
    pdf, pages = _build(ctx, 1.0, compact=False)
    for f in COMPACT_STEPS:
        if pages == 1:
            break
        pdf2, pages2 = _build(ctx, f, compact=True)
        if pages2 == 1:
            pdf, pages = pdf2, 1
    return pdf


COMPACT_STEPS = (1.0, 0.92, 0.86, 0.8, 0.75)


def _styles(f: float) -> dict:
    def sc(name, base):
        return ParagraphStyle(f"{name}_{f}", parent=base, fontSize=base.fontSize * f, leading=base.leading * f)
    return {k: (sc(k, v) if f != 1.0 else v) for k, v in {"body": _body, "body_c": _body_c, "body_r": _body_r, "bold": _bold, "bold_c": _bold_c, "bold_r": _bold_r,
                                                          "small": _small, "band": _band, "company": _company, "words": _words}.items()}


def _build(ctx: dict, f: float, compact: bool) -> tuple:
    S = _styles(f)
    gap = 3 if compact else 6
    pad = 2 if compact else 4
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=24 if not compact else 18, bottomMargin=22 if not compact else 16,
                            title=f"Purchase Order {ctx['po']['number']}", author=ctx["company"].get("name") or "Nishka Jewellery LLC")
    el: List = []
    co = ctx["company"]
    # ── header: date + company (left) · wordmark (right) ──
    left = [Paragraph(_esc(co.get("name")), S["company"])]   # pt.554 — no 'DATE:' line on top; the PO date sits next to the PO number
    for ln in co.get("address_lines") or []:
        left.append(Paragraph(_esc(ln), S["body"]))
    right = _logo_cell(ctx)
    head = Table([[left, right]], colWidths=[CONTENT_W - 150, 150])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    el += [head, Spacer(1, gap + 2)]
    # ── pink band ──
    band = Table([[Paragraph("PURCHASE ORDER", S["band"])]], colWidths=[CONTENT_W], rowHeights=[22 * f])
    band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PINK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    el.append(band)
    if ctx.get("bill_note"):   # pt.560 — bill PO: recorded for the books, never sent to the supplier
        el += [Spacer(1, 3), Paragraph(f"<font color='#B42318'><b>{_esc(ctx['bill_note'])}</b></font>", S["body_c"]), Spacer(1, 3)]
    half = CONTENT_W / 2
    d, i = ctx["deliver_to"], ctx["invoice_to"]
    po = ctx["po"]
    def _block(x: dict, label: str = "Cost center name") -> list:   # pt.350 — blank phone / TRN lines are left out instead of printing "Phone:" with nothing
        cell = [_kv(S, label, x.get("name")), _kv(S, "Address", x.get("address"))]
        if x.get("phone"):
            cell.append(_kv(S, "Phone", x["phone"]))
        if x.get("trn"):
            cell.append(_kv(S, "TRN", x["trn"]))
        if x.get("trade_licence"):   # pt.553
            cell.append(_kv(S, "Trade licence no.", x["trade_licence"]))
        if x.get("email"):   # pt.582 — the store's own e-mail (Branch Management)
            cell.append(_kv(S, "E-mail", x["email"]))
        if x.get("import_code"):   # pt.552 — import POs (supplier outside the UAE)
            cell.append(_kv(S, "Import code", x["import_code"]))
        return cell
    dcell = _block(d, "Store name")   # pt.582 — the store the goods go to (may differ from the cost center)
    icell = _block(i) + [_kv(S, "PO number", po.get("number"))]
    blocks = Table([[Paragraph("Delivery to:", S["bold"]), Paragraph("Invoice to:", S["bold"])], [dcell, icell]], colWidths=[half, half])
    blocks.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), GREY), ("GRID", (0, 0), (-1, -1), 0.75, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    el.append(blocks)
    # ── Supplier information ──
    s = ctx["supplier"]
    scell = [_kv(S, "Supplier name", s.get("name"))]
    addr_lines = [str(x).strip() for x in (s.get("address_lines") or []) if str(x or "").strip()]
    if addr_lines:   # pt.350 — line 1 after the label, line 2 (area / city / country) underneath
        scell.append(Paragraph(f"<b>Address:</b> {_esc(addr_lines[0])}" + "".join(f"<br/>{_esc(x)}" for x in addr_lines[1:]), S["body"]))
    if s.get("contact_person"):
        scell.append(_kv(S, "Contact person", s["contact_person"]))
    if s.get("email"):
        scell.append(_kv(S, "Email", s["email"]))
    if s.get("phones"):
        scell.append(_kv(S, "Phone" if len(s["phones"]) == 1 else "Phones", " · ".join(s["phones"])))
    if s.get("trn"):
        scell.append(_kv(S, s.get("tax_label") or "TRN", s["trn"]))   # pt.545 — Indian suppliers: GSTIN
    if s.get("iec_code"):
        scell.append(_kv(S, "IEC code", s["iec_code"]))   # pt.552 — Indian exporter's Importer-Exporter Code
    if s.get("website"):
        scell.append(_kv(S, "Website", s["website"]))
    cur = po.get("currency") or "AED"
    pcell = [_kv(S, "PO number", po.get("number")), _kv(S, "PO date", po.get("date")), _kv(S, "Valid till", po.get("valid_till") or ""), _kv(S, "Version number", po.get("version", 0)),
             _kv(S, "Credit period in days", po.get("credit_days", 0)), Paragraph(f"<b>PO currency:</b> {_esc(cur)} {currency_mark(cur, S['body'].fontSize) if str(cur).upper() == 'AED' else ''}", S["body"])]
    sup = Table([[Paragraph("Supplier information:", S["bold"]), ""], [scell, pcell]], colWidths=[half, half])
    sup.setStyle(TableStyle([
        ("SPAN", (0, 0), (1, 0)), ("BACKGROUND", (0, 0), (-1, 0), GREY), ("GRID", (0, 0), (-1, -1), 0.75, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    el += [sup, Spacer(1, gap + 2)]
    # ── line items ── (pt.544: gold / diamond POs get Gross / Net weight columns; "—" price for lines priced as a whole; no VAT rows when VAT is off)
    mark = currency_mark(cur, S["body"].fontSize)          # pt.350 — the Dirham sign instead of "AED"
    lines = list(ctx.get("lines") or [])
    weights = bool(ctx.get("weights"))
    all_total = bool(lines) and all(ln.get("price_is_total") for ln in lines)   # every line priced as a whole → no Price/Unit column
    disc_on = any(float(ln.get("discount") or 0) > 0 for ln in lines)   # pt.580 — supplier discount: price before discount · discount · net amount
    if weights:
        cols = [("SI<br/>NO", 30), ("Item", None), ("Gross Wt.<br/>(g)", 62), ("Net Wt.<br/>(g)", 62), ("Pieces", 54)] + ([] if all_total else [(f"Price/Unit<br/>({mark})", 70)]) + [(f"Amount<br/>({mark})", 88)]   # pt.552 — gold / diamond: pieces
    elif disc_on:
        cols = [("SI<br/>NO", 30), ("Item", None), ("Brand name", 58), (f"Price/Unit<br/>({mark})", 66), ("Quantity", 58), (f"Discount<br/>({mark})", 62), (f"Net amount<br/>({mark})", 74)]
    else:
        cols = [("SI<br/>NO", 36), ("Item", None), ("Brand name", 80), (f"Price/Unit<br/>({mark})", 70), ("Quantity", 60), (f"Amount<br/>({mark})", 75)]
    fixed = sum(w for _, w in cols if w)
    widths = [w or (CONTENT_W - fixed) for _, w in cols]
    k = len(widths)
    rows = [[Paragraph(h, S["bold_c"]) for h, _ in cols]]
    gsum = nsum = 0.0
    for n, ln in enumerate(lines, 1):
        item = f"<b>{_esc(ln.get('item'))}</b>"
        if ln.get("model"):   # pt.350 — model number under the item name
            item += f"<br/><font size={9.5 * f:.1f}>Model: {_esc(ln['model'])}</font>"
        if weights and ln.get("brand"):
            item += f"<br/><font size={9.5 * f:.1f}>Brand: {_esc(ln['brand'])}</font>"
        if ln.get("ornament"):   # pt.552 — gold / studded / diamond … on ornament POs
            item += f"<br/><font size={9.5 * f:.1f} color='#8A6A12'>{_esc(ln['ornament'])}</font>"
        if ln.get("asset"):   # pt.515 — company asset (IT / furniture); tags once the goods are received
            item += f"<br/><font size={9.5 * f:.1f} color='#D83A5D'>Company asset{': ' + _esc(', '.join(ln.get('asset_tags') or [])) if ln.get('asset_tags') else ' — tag on receipt'}</font>"
        has_disc = float(ln.get("discount") or 0) > 0
        if weights and has_disc:
            item += f"<br/><font size={9.5 * f:.1f}>Less discount: {_money(ln['discount'])}</font>"
        price = Paragraph("—" if ln.get("price_is_total") and float(ln.get("qty") or 0) != 1 else _money(ln.get("list_price") if has_disc and not weights and ln.get("list_price") is not None else ln.get("unit_price")), S["body_r"])
        if weights:
            gsum += float(ln.get("gross_weight") or 0)
            nsum += float(ln.get("net_weight") or 0)
            rows.append([Paragraph(str(n), S["body_c"]), Paragraph(item, S["body"]), Paragraph(_wt(ln.get("gross_weight")), S["body_r"]), Paragraph(_wt(ln.get("net_weight")), S["body_r"]),
                         Paragraph(_pcs(ln.get("qty")), S["body_r"])] + ([] if all_total else [price]) + [Paragraph(_money(ln.get("amount")), S["body_r"])])
        elif disc_on:
            rows.append([Paragraph(str(n), S["body_c"]), Paragraph(item, S["body"]), Paragraph(_esc(ln.get("brand") or ""), S["body_c"]), price, Paragraph(_qty(ln.get("qty")), S["body_r"]),
                         Paragraph(f"− {_money(ln['discount'])}" if has_disc else "—", S["body_r"]), Paragraph(_money(ln.get("amount")), S["body_r"])])
        else:
            rows.append([Paragraph(str(n), S["body_c"]), Paragraph(item, S["body"]), Paragraph(_esc(ln.get("brand") or ""), S["body_c"]),
                         price, Paragraph(_qty(ln.get("qty")), S["body_r"]), Paragraph(_money(ln.get("amount")), S["body_r"])])
    n_lines = len(rows) - 1
    vat_on = float(ctx.get("vat_pct") or 0) > 0 or float(ctx.get("vat") or 0) > 0
    totals = [("Total", ctx.get("subtotal"), False), (f"Vat @ {float(ctx.get('vat_pct') or 0):g}%", ctx.get("vat"), False), ("Total Amount Include Vat", ctx.get("total"), True)] if vat_on \
        else [("Total Amount (VAT not applicable)", ctx.get("total"), True)]
    st = [
        ("BACKGROUND", (0, 0), (-1, 0), GREY), ("GRID", (0, 0), (-1, n_lines), 0.75, LINE), ("BOX", (0, 0), (-1, -1), 0.75, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), pad), ("BOTTOMPADDING", (0, 0), (-1, -1), pad + 1),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    if n_lines:
        st.append(("BACKGROUND", (0, 1), (0, n_lines), GREY_SOFT))
    for i, (label, value, bold) in enumerate(totals):
        r = n_lines + 1 + i
        lab, val = Paragraph(label, S["bold_r" if bold else "body_r"]), Paragraph(f"{mark + ' ' if str(cur).upper() == 'AED' else ''}{_money(value)}", S["bold_r" if bold else "body_r"])   # USD / INR: the code is in the column header
        if weights and i == 0:   # weight totals sit under their columns on the first totals row
            rows.append([lab, "", Paragraph(_wt(gsum), S["bold_r"]), Paragraph(_wt(nsum), S["bold_r"])] + [""] * (k - 5) + [val])
            st += [("SPAN", (0, r), (1, r)), ("SPAN", (4, r), (k - 2, r)), *[("LINEBEFORE", (c, r), (c, r), 0.75, LINE) for c in (2, 3, 4, k - 1)]]
        else:
            rows.append([lab] + [""] * (k - 2) + [val])
            st += [("SPAN", (0, r), (k - 2, r)), ("LINEBEFORE", (k - 1, r), (k - 1, r), 0.75, LINE)]
        st.append(("LINEBELOW", (0, r), (-1, r), 0.75, LINE))
    st.append(("BACKGROUND", (0, len(rows) - 1), (-1, len(rows) - 1), GREY))
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle(st))
    el += [t, Spacer(1, gap)]
    # ── amount in words (+ the AED equivalent of a USD / INR order, for Nishka's records) ──
    wrows = [[Paragraph(_esc(ctx.get("words")), S["words"])]]
    eq = ctx.get("aed_equivalent")
    if eq:
        wrows.append([Paragraph(f"AED equivalent: {currency_mark('AED', S['small'].fontSize)} {_money(eq.get('amount'))}" + (f" (at {_esc(eq.get('rate_text'))})" if eq.get("rate_text") else ""), ParagraphStyle(f"eq_{f}", parent=S["small"], alignment=TA_CENTER))])
    words = Table(wrows, colWidths=[CONTENT_W])
    words.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.75, LINE), ("TOPPADDING", (0, 0), (-1, -1), pad + 1), ("BOTTOMPADDING", (0, 0), (-1, -1), pad + 2)]))
    el += [words, Spacer(1, gap)]
    # ── payment terms ──
    terms = [Paragraph(f"{k_}. {_esc(x)}", S["small"]) for k_, x in enumerate(ctx.get("terms") or [], 1)]
    if ctx.get("payment_condition"):   # pt.544 — e.g. "Advance payment prior to delivery"
        terms.insert(0, Paragraph(f"<b>Payment condition:</b> {_esc(ctx['payment_condition'])}", S["body"]))
    tt = Table([[Paragraph("Payment terms &amp; other remarks:", S["bold"])], [terms or Paragraph("—", S["small"])]], colWidths=[CONTENT_W])
    tt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), GREY), ("BOX", (0, 0), (-1, -1), 0.75, LINE), ("LINEBELOW", (0, 0), (-1, 0), 0.75, LINE),
                            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 6)]))
    el += [tt, Spacer(1, gap)]
    # ── reference + signatures: kept together on one page ──
    ref = [Paragraph(f"<b>REF #:</b> {_esc(ctx.get('ref_no') or '')}", S["body"]), Paragraph(f"<b>DATE:</b> {_esc(ctx.get('ref_date') or '')}", S["body"]), Spacer(1, gap)]
    signers = list(ctx.get("signers") or [])[:4] or [{"label": "", "name": ""}]
    cols = len(signers)   # pt.519 — Marketing POs carry 4 boxes · pt.561 — one box per person (same person merged)
    third = CONTENT_W / cols
    lab = ParagraphStyle(f"sig4_{f}", parent=S["bold_c"], fontSize=8.5 * f, leading=11 * f) if cols == 4 else S["bold_c"]  # one line per label in 4 boxes
    sig = Table([[Paragraph(_esc(x.get("label")), lab) for x in signers],
                 [_sig_image(x.get("image")) for x in signers],
                 [Paragraph(_esc(x.get("name") or ""), S["body_c"]) for x in signers]], colWidths=[third] * cols,
                rowHeights=[19 * f, 46 if compact else 52, 19 * f])
    sig.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), GREY), ("BOX", (0, 0), (-1, -1), 0.75, LINE), ("LINEBELOW", (0, 0), (-1, 0), 0.75, LINE),
        *[("LINEBEFORE", (c, 0), (c, -1), 0.75, LINE) for c in range(1, cols)],
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 1), (-1, 1), "CENTER"),
    ]))
    el.append(KeepTogether(ref + [_Sealed(sig, ctx["seal"]) if ctx.get("seal") else sig, Spacer(1, gap), _acceptance(ctx, S, f, compact)]))
    doc.build(el)
    return buf.getvalue(), doc.page


def _acceptance(ctx: dict, S: dict, f: float, compact: bool) -> Table:
    """pt.561 — supplier acceptance box under the signatures (every PO): name · signature & stamp · date, or the e-mail confirmation."""
    acc = ctx.get("acceptance") or {}
    sup = _esc((ctx.get("supplier") or {}).get("name") or "the supplier").upper()
    sign = Paragraph(f"<b>Confirmed online</b> ({_esc(acc.get('via'))})", S["body_c"]) if acc else Paragraph("Signature &amp; company stamp", S["body_c"])
    t = Table([[Paragraph(f"FOR {sup} (SUPPLIER ACCEPTANCE)", S["bold_c"]), "", ""],
               [Paragraph(f"<b>Name:</b> {_esc(acc.get('name') or '')}", S["body"]), sign, Paragraph(f"<b>Date:</b> {_esc(acc.get('date') or '')}", S["body"])],
               [Paragraph("Or accept online with the Confirm link in our e-mail, or simply reply to that e-mail.", S["small"]), "", ""]],
              colWidths=[CONTENT_W * 0.34, CONTENT_W * 0.38, CONTENT_W * 0.28], rowHeights=[19 * f, 36 if compact else 42, 15 * f])
    t.setStyle(TableStyle([("SPAN", (0, 0), (-1, 0)), ("SPAN", (0, 2), (-1, 2)), ("BACKGROUND", (0, 0), (-1, 0), GREY), ("BOX", (0, 0), (-1, -1), 0.75, LINE),
                           ("LINEBELOW", (0, 0), (-1, 0), 0.75, LINE), ("LINEABOVE", (0, 2), (-1, 2), 0.75, LINE), ("LINEBEFORE", (1, 1), (2, 1), 0.75, LINE),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("VALIGN", (1, 1), (1, 1), "BOTTOM")]))
    return t
