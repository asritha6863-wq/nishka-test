"""pt.355 — Traveler Trip Pack: one PDF per trip — cover · itinerary · hotel · travelers (passports masked) · contacts,
then every e-ticket / voucher / attachment merged behind it (PDFs appended, images placed on their own page)."""
import logging
from io import BytesIO
from typing import Optional

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from helpers import pii
from helpers.po_pdf import _esc, _logo_cell, currency_mark

logger = logging.getLogger(__name__)
BLUE = colors.HexColor("#1D4ED8")
INK = colors.HexColor("#111827")
GREY = colors.HexColor("#6B7280")
LINE = colors.HexColor("#E5E7EB")
_h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=INK)
_h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=BLUE, spaceBefore=10, spaceAfter=4)
_body = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14, textColor=INK)
_small = ParagraphStyle("small", fontName="Helvetica", fontSize=8.5, leading=11, textColor=GREY)
_eyebrow = ParagraphStyle("eyebrow", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=BLUE)
_cell = ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=12, textColor=INK)
_cell_b = ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=INK)


def _money(v, cur: str) -> str:
    return f"{currency_mark(cur, 10)} {float(v or 0):,.2f}" if str(cur or "AED").upper() == "AED" else f"{'₹' if cur == 'INR' else '$' if cur == 'USD' else cur} {float(v or 0):,.2f}"


def _kv_table(rows: list, col: float = 42 * mm) -> Table:
    data = [[Paragraph(_esc(k), _small), Paragraph(str(v) if isinstance(v, str) and v.startswith("<") else _esc(v), _cell)] for k, v in rows if v not in (None, "")]
    t = Table(data, colWidths=[col, 180 * mm - col - 10 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.4, LINE), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    return t


def _grid(head: list, rows: list, widths: list) -> Table:
    data = [[Paragraph(_esc(h), _cell_b) for h in head]] + [[Paragraph(_esc(c), _cell) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFF6FF")), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]))
    return t


def _option(doc: dict, part: str) -> dict:
    sel = doc.get("selection") or {}
    return next((o for o in (doc.get("options") or {}).get(part, []) if o.get("option_id") == sel.get(f"{part}_option_id")), None) or {}


def build_cover(doc: dict, s: dict, lines: list, viewer_id: str, reveal_all: bool, ddmmyyyy, logo: Optional[bytes] = None) -> bytes:
    """The typed part of the pack (A4). `lines` = active travelers (profiles already decrypted into `profile`)."""
    buf = BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=14 * mm, title=f"Trip pack {doc.get('number')}", author="Nishka One")
    cur = doc.get("currency") or "AED"
    bk, fo, ho = doc.get("booking") or {}, _option(doc, "flight"), _option(doc, "hotel")
    dates = ddmmyyyy(doc.get("depart_date")) + (f" – {ddmmyyyy(doc.get('return_date'))}" if doc.get("return_date") else "")
    el = []
    head = Table([[[Paragraph("NISHKA ONE · TRAVEL", _eyebrow), Paragraph(f"Trip pack · {_esc(doc.get('number'))}", _h1),
                    Paragraph(f"{_esc(doc.get('from_city'))} → {_esc(doc.get('to_city'))} · {_esc(dates)}", _body)], _logo_cell({"logo": logo})]], colWidths=[125 * mm, 55 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    el += [head, Spacer(1, 6)]
    el.append(_kv_table([("Status", doc.get("status_label") or doc.get("status")), ("Reason", f"{doc.get('reason_label') or ''} — {doc.get('reason') or ''}"), ("Requested by", (doc.get("requested_by") or {}).get("name")),
                         ("Cost center · project", " · ".join(x for x in [doc.get("cost_center"), doc.get("project")] if x)), ("Travelers", ", ".join(t["name"] for t in lines)),
                         ("Trip type", {"one_way": "One-way", "return": "Return", "multi_city": "Multi-city"}.get(doc.get("trip_type"), doc.get("trip_type")))]))
    el.append(Paragraph("Itinerary", _h2))
    fl = bk.get("flight") or {}
    if (doc.get("flight") or {}).get("status") == "booked" or fo:
        rows = [("Airline", fo.get("airline") or fl.get("airline")), ("Flights", fo.get("flight_numbers")), ("Cabin", str(fo.get("cabin_class") or (doc.get("flight") or {}).get("cabin_class") or "").replace("_", " ").title()),
                ("Outbound", " → ".join(x for x in [fo.get("depart_at"), fo.get("arrive_at")] if x)), ("Return", " → ".join(x for x in [fo.get("return_depart_at"), fo.get("return_arrive_at")] if x)),
                ("Baggage", fo.get("baggage") or (doc.get("flight") or {}).get("baggage")), ("PNR", fl.get("pnr")), ("Fare rules", fo.get("rules"))]
        el.append(_kv_table(rows))
        tix = [(t["name"], (t.get("ticket") or {}).get("ticket_no") or "—") for t in lines if reveal_all or t["employee_id"] == viewer_id]
        if tix and any(x[1] != "—" for x in tix):
            el += [Spacer(1, 4), _grid(["Traveler", "Ticket number"], tix, [100 * mm, 70 * mm])]
    else:
        el.append(Paragraph("No flight on this trip." if not (doc.get("flight") or {}).get("required") else "Flight not booked yet.", _small))
    for leg in doc.get("multi_city") or []:
        el.append(Paragraph(f"Leg: {_esc(leg.get('from_city'))} → {_esc(leg.get('to_city'))} · {_esc(ddmmyyyy(leg.get('date')))}", _body))
    el.append(Paragraph("Hotel", _h2))
    ht, h = bk.get("hotel") or {}, doc.get("hotel") or {}
    if h.get("required"):
        el.append(_kv_table([("Hotel", ho.get("name") or ht.get("name")), ("Address", ho.get("address")), ("Check-in · check-out", f"{ddmmyyyy(h.get('check_in'))} → {ddmmyyyy(h.get('check_out'))} · {h.get('nights')} night(s)"),
                             ("Room", ho.get("room_type") or h.get("room_type")), ("Confirmation", ht.get("confirmation_no") or "not booked yet"), ("Distance", ho.get("distance")), ("Note", ho.get("note"))]))
    else:
        el.append(Paragraph("No hotel on this trip.", _small))
    if doc.get("other"):
        el.append(Paragraph("Other", _h2))
        el.append(_kv_table([("Transport", "Airport transfer / local transport arranged" if (doc.get("other") or {}).get("transfer_needed") else "No transfer"), ("Notes", (doc.get("other") or {}).get("notes"))]))
    el.append(Paragraph("Travelers", _h2))
    trows = []
    for t in lines:
        p = t.get("profile") or {}
        own = reveal_all or t["employee_id"] == viewer_id
        name = " ".join(x for x in [p.get("first_name"), p.get("middle_name"), p.get("last_name")] if x) or t["name"]
        pn = p.get("passport_number") or ""
        trows.append([name, t.get("designation") or t.get("department") or "", p.get("nationality") or "", (pn if own else pii.mask(pn)) if pn else "—", ddmmyyyy(p.get("passport_expiry")) or "—", p.get("mobile") if own else ""])
    el.append(_grid(["Name (as per passport)", "Designation", "Nationality", "Passport", "Expiry", "Mobile"], trows, [52 * mm, 34 * mm, 24 * mm, 30 * mm, 20 * mm, 20 * mm]))
    el.append(Paragraph("Passport numbers are masked for everyone except the traveler and the travel desk.", _small))
    el.append(Paragraph("Contacts", _h2))
    crow = [("Travel desk", s.get("desk_contact") or ", ".join(p.get("name") for p in doc.get("desk_people") or [])), ("Emergency (company)", s.get("emergency_contact"))]
    for t in lines:
        p = t.get("profile") or {}
        if (reveal_all or t["employee_id"] == viewer_id) and p.get("emergency_name"):
            crow.append((f"{t['name'].split(' ')[0]} — emergency", f"{p.get('emergency_name')} ({p.get('emergency_relation') or 'contact'}) · {p.get('emergency_phone') or ''}"))
    el.append(_kv_table(crow, col=48 * mm))
    if bk:
        el.append(Paragraph("Costs (for reference)", _h2))
        rows = [("Flight", _money((bk.get("flight") or {}).get("cost"), cur) if bk.get("flight") else None), ("Hotel", _money((bk.get("hotel") or {}).get("cost"), cur) if bk.get("hotel") else None),
                ("Other", _money((bk.get("other") or {}).get("cost"), cur) if bk.get("other") else None), ("Total", _money(bk.get("actual_total"), cur))]
        el.append(_kv_table(rows))
    el += [Spacer(1, 10), Paragraph("Generated by Nishka One. Attached behind this page: e-tickets, hotel voucher and trip documents.", _small)]
    pdf.build(el)
    return buf.getvalue()


def _image_page(data: bytes, title: str) -> Optional[bytes]:
    try:
        reader = ImageReader(BytesIO(data))
        iw, ih = reader.getSize()
    except Exception:  # noqa: BLE001 — HEIC etc. that PIL cannot open are skipped
        return None
    buf = BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    max_w, max_h = 180 * mm, 250 * mm
    scale = min(max_w / iw, max_h / ih, 1.0 if iw < max_w else max_w / iw)
    pdf.build([Paragraph(_esc(title), _h2), Image(BytesIO(data), width=iw * scale, height=ih * scale)])
    return buf.getvalue()


def merge_pack(cover: bytes, attachments: list) -> bytes:
    """attachments: [(title, content_type, bytes)] — PDFs appended page by page, images on one page each; unreadable files are skipped."""
    w = PdfWriter()
    w.append(PdfReader(BytesIO(cover)))
    for title, ctype, data in attachments:
        try:
            if (ctype or "").lower() == "application/pdf" or data[:4] == b"%PDF":
                w.append(PdfReader(BytesIO(data), strict=False))
            else:
                page = _image_page(data, title)
                if page:
                    w.append(PdfReader(BytesIO(page)))
        except Exception as e:  # noqa: BLE001
            logger.warning("[trip-pack] skipped %s: %s", title, e)
    out = BytesIO()
    w.write(out)
    return out.getvalue()
