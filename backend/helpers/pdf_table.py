"""
Reusable table-to-PDF helper.

Used by all the "Download PDF" buttons on report pages that don't need
the full Sales Dashboard layout — just a clean tabular export with a
title, period label, optional KPI summary row, and a paginated table.

Built 13/05/2026 as part of the rollout that put a PDF button on every
report page (Branch Performance, Incentive Audit, Top Salespeople, etc.).
The full Sales Dashboard PDF lives in `routes/sales_dashboard.py::_generate_pdf`
because it has a custom dashboard layout — this helper is for everything else.
"""
from __future__ import annotations
from datetime import datetime
from typing import List, Tuple, Optional, Any
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, Flowable,
)


# Nishka brand palette — same maroon used in the mobile theme.
BRAND = colors.HexColor("#992D5A")
BRAND_LIGHT = colors.HexColor("#FFF0F5")
GRID = colors.HexColor("#E5E7EB")
TEXT_DARK = colors.HexColor("#111827")
TEXT_MUTED = colors.HexColor("#6B7280")


def _make_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "t", parent=base["Title"], fontSize=18, textColor=BRAND,
            spaceAfter=4, alignment=0,  # left
        ),
        "subtitle": ParagraphStyle(
            "st", parent=base["Normal"], fontSize=10, textColor=TEXT_MUTED,
            spaceAfter=10,
        ),
        "section": ParagraphStyle(
            "se", parent=base["Heading2"], fontSize=12, textColor=TEXT_DARK,
            spaceBefore=8, spaceAfter=4,
        ),
        "footer": ParagraphStyle(
            "fo", parent=base["Normal"], fontSize=7, textColor=TEXT_MUTED,
            alignment=2,  # right
        ),
    }


def generate_table_pdf(
    title: str,
    columns: List[str],
    rows: List[List[Any]],
    period_label: str = "",
    summary_kpis: Optional[List[Tuple[str, str]]] = None,
    col_widths: Optional[List[float]] = None,
    landscape_mode: bool = True,
    note: Optional[str] = None,
) -> bytes:
    """Build a PDF with a header + optional KPI strip + tabular rows.

    Args:
        title: Big maroon heading at the top.
        columns: Column header labels.
        rows: List of rows (each row = list of cell values, same length as columns).
        period_label: Subtitle like "May 2026" or "YTD 2026 (01/01 → 31/05)".
        summary_kpis: Optional list of (label, value) tuples rendered as
            a horizontal KPI strip above the table.
        col_widths: Optional explicit column widths in mm.
        landscape_mode: True (default) gives more horizontal room for wide
            tables; False renders portrait A4.
        note: Optional footer note (e.g. "Sorted by GP desc").

    Returns:
        Raw PDF bytes ready to wrap in a StreamingResponse.
    """
    buf = BytesIO()
    pagesize = landscape(A4) if landscape_mode else A4
    doc = SimpleDocTemplate(
        buf, pagesize=pagesize,
        leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=14 * mm, bottomMargin=14 * mm,
        title=title, author="Nishka One",
    )
    styles = _make_styles()
    story: list = []

    # --- Header
    story.append(Paragraph(title, styles["title"]))
    sub_bits = []
    if period_label:
        sub_bits.append(period_label)
    sub_bits.append(f"Generated {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    story.append(Paragraph(" · ".join(sub_bits), styles["subtitle"]))

    # --- KPI strip
    if summary_kpis:
        kpi_data = [
            [Paragraph(f"<b>{label}</b>", styles["subtitle"]) for label, _ in summary_kpis],
            [Paragraph(value, styles["section"]) for _, value in summary_kpis],
        ]
        kpi_table = Table(kpi_data, hAlign="LEFT")
        kpi_table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.5, GRID),
            ("INNERGRID", (0, 0), (-1, -1), 0.25, GRID),
            ("BACKGROUND", (0, 0), (-1, 0), BRAND_LIGHT),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(kpi_table)
        story.append(Spacer(1, 6))

    # --- Main table
    if not rows:
        story.append(Paragraph("<i>No rows match this period.</i>", styles["subtitle"]))
    else:
        body = [columns] + [[_cell(c) for c in row] for row in rows]
        widths = [w * mm for w in col_widths] if col_widths else None
        table = Table(body, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            # Header row
            ("BACKGROUND", (0, 0), (-1, 0), BRAND),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
            # Body
            ("FONTSIZE", (0, 1), (-1, -1), 8.5),
            ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_DARK),
            ("GRID", (0, 0), (-1, -1), 0.25, GRID),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(table)

    # --- Footer note
    if note:
        story.append(Spacer(1, 8))
        story.append(Paragraph(f"<i>{note}</i>", styles["footer"]))

    doc.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    return buf.getvalue()


def _cell(value: Any) -> Any:
    """Stringify a cell value safely for ReportLab. ReportLab Flowables
    (e.g. a Paragraph used for a multi-line/styled cell — like a salesperson
    name with a cross-branch sub-line) are passed through untouched."""
    if isinstance(value, Flowable):
        return value
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def _page_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(TEXT_MUTED)
    page = canvas.getPageNumber()
    canvas.drawRightString(
        doc.pagesize[0] - 12 * mm, 8 * mm,
        f"Nishka One · {datetime.now().strftime('%d/%m/%Y')} · page {page}",
    )
    canvas.restoreState()
